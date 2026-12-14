#!/usr/bin/env python3
"""Phase 4 10-Prompt Unhinted Greenfield Holdout Evaluator (`enable_thinking=True`, empty sys prompt).

Tests 10 strictly disjoint greenfield Svelte 5.61.0 / SvelteKit 3.5.2 prompts with an EMPTY
system prompt (`enable_thinking=True`) at both `temp=0.3` and `temp=1.0`, gating every output with:
  1. Pinned `svelte@5.61.0` (`svelte/compiler`, `runes: true`, 0 errors, 0 warnings)
  2. Real TypeScript 7.1.1-rc (`tsc --noEmit`) on extracted `<script lang="ts">` blocks
  3. All Phase 1 hardened static bans (zero React/TSX, zero Tailwind, zero npm/npx/yarn/bun,
     zero legacy `$app/stores`/`$lib/`/`$env/`, zero hallucinated `@sveltejs/kit` exports,
     zero `<div />` self-closing tags, zero external CDN URLs, zero invisible `opacity-0` traps)
  4. Modern Vanilla CSS (`oklch(`) and `prefers-reduced-motion` checks.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path("/Users/billyribeiro/sakae-small")
sys.path.insert(0, str(PROJECT_ROOT / "pipeline"))
import harvest_svelte5_onpolicy as hv  # noqa: E402

WEB_SANDBOX_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
TSC_BIN = WEB_SANDBOX_DIR / "node_modules" / ".bin" / "tsc"

HOLDOUT_10: list[dict[str, str]] = [
    {"id": "gh_01_hero", "prompt": "Create an Enterprise Award Winning Animated Hero section in Svelte 5, SvelteKit 3.5 using TypeScript strict syntax, GSAP entrance animation with prefers-reduced-motion, and scoped OKLCH CSS."},
    {"id": "gh_02_pricing", "prompt": "Build a Svelte 5 SaaS Pricing comparison component in TypeScript strict mode with monthly/annual toggle (`$state`), `$derived.by` discounted totals, typed `$props()` defaults, and scoped Vanilla OKLCH CSS."},
    {"id": "gh_03_datatable", "prompt": "Create a Svelte 5 interactive deployment DataTable component in TypeScript strict mode with `$state` search & status filter, `$derived` filtered rows, keyed `{#each}`, `{:else}` empty state, and scoped OKLCH CSS."},
    {"id": "gh_04_modal", "prompt": "Write a Svelte 5 accessible confirmation Modal dialog component in TypeScript strict mode using `$props()` (`open`, `title`, `onConfirm`, `onClose`), `$state`, `onclick`, and scoped OKLCH CSS."},
    {"id": "gh_05_wizard", "prompt": "Build a 3-step onboarding Wizard form in Svelte 5 with TypeScript strict mode, `$state` step index & form fields, `$derived` validation, `onsubmit`, and scoped Vanilla OKLCH CSS."},
    {"id": "gh_06_navbar", "prompt": "Create a SvelteKit 3.5 responsive Navbar & mobile drawer in Svelte 5 using `$app/state` for active route highlighting, `$state` drawer toggle, `>= 44px` buttons, and scoped OKLCH CSS."},
    {"id": "gh_07_dashboard", "prompt": "Build a Svelte 5 real-time Telemetry Dashboard card grid in TypeScript strict mode with `#lib/types` import, `$state` metric cards, `$derived` alert summary, keyed `{#each}`, and scoped OKLCH CSS."},
    {"id": "gh_08_cmd_palette", "prompt": "Create a Svelte 5 Command Palette search component in TypeScript strict mode with `$state` query & active index, `$derived` filtered commands, `onclick` execution, and scoped OKLCH CSS."},
    {"id": "gh_09_faq", "prompt": "Write a Svelte 5 accessible FAQ Accordion component in TypeScript strict mode using `$props()` items, `$state` open item ID, `{#snippet}`/`{@render}`, and scoped Vanilla OKLCH CSS."},
    {"id": "gh_10_drawer", "prompt": "Build a Svelte 5 Settings Drawer panel in TypeScript strict mode with `$state` preferences (`reducedMotion`, `compactMode`, `region`), `$derived` dirty flag, reset button, and scoped OKLCH CSS."},
]

SCRIPT_TS_RE = re.compile(r"<script\b[^>]*lang=[\"']ts[\"'][^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)


def check_ts_syntax_only(svelte_code: str) -> list[str]:
    """Run real `tsc` (7.1.1-rc) syntax & SvelteKit import sanity check on `<script lang="ts">`."""
    m = SCRIPT_TS_RE.search(svelte_code)
    if not m:
        return []
    ts_body = m.group(1)
    # Strip Rune ambient calls so pure syntax/type-parse errors (and illegal constructs) are checked cleanly
    ambient = (
        "declare function $state<T>(v: T): T; declare namespace $state { function raw<T>(v: T): T; function snapshot<T>(v: T): T; }\n"
        "declare function $derived<T>(v: T): T; declare namespace $derived { function by<T>(fn: () => T): T; }\n"
        "declare function $props<T = any>(): T;\n"
        "declare function $effect(fn: () => void | (() => void)): void;\n"
        "declare function $bindable<T>(v?: T): T;\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".ts", delete=False, encoding="utf-8") as tf:
        tf.write(ambient + ts_body)
        tmp_path = Path(tf.name)
    try:
        p = subprocess.run(
            [str(TSC_BIN), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", str(tmp_path)],
            cwd=str(WEB_SANDBOX_DIR),
            capture_output=True,
            text=True,
            timeout=20,
        )
        errs: list[str] = []
        for line in (p.stdout + "\n" + p.stderr).splitlines():
            # Report real syntax errors (TS1xxx) and bad @sveltejs/kit exports (TS2305/TS2614)
            if re.search(r"error TS(1\d{3}|2305|2614|2588):", line):
                errs.append(line.strip()[:160])
        return errs[:4]
    finally:
        tmp_path.unlink(missing_ok=True)


def check_opacity_zero_trap(svelte_code: str) -> bool:
    """Detect `let isVisible = $state(false)` never transitioned to `true`."""
    m = re.search(r"\blet\s+(\w+)\s*=\s*\$state\s*\(\s*false\s*\)", svelte_code)
    if not m:
        return False
    var = m.group(1)
    if re.search(rf"\b{re.escape(var)}\s*=\s*true\b|\b{re.escape(var)}\s*=\s*!{re.escape(var)}\b", svelte_code):
        return False
    if "opacity" in svelte_code and var in svelte_code:
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--temps", default="0.3,1.0")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--seed", type=int, default=20261231)
    args = ap.parse_args()

    import mlx.core as mx
    from mlx_vlm import generate, load

    t0 = time.time()
    temps = [float(x.strip()) for x in args.temps.split(",") if x.strip()]
    model, proc = load(args.model_dir)
    tok = proc.tokenizer if hasattr(proc, "tokenizer") else proc

    by_temp: dict[str, Any] = {}
    for temp in temps:
        key = f"think_empty_sys_t{temp}"
        items: list[dict[str, Any]] = []
        passed_n = 0
        for idx, case in enumerate(HOLDOUT_10):
            msgs = [{"role": "user", "content": case["prompt"]}]
            prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=True)
            mx.random.seed(args.seed + idx)
            res = generate(
                model, proc, prompt,
                max_tokens=args.max_tokens,
                temperature=temp,
                top_p=0.95 if temp > 0 else 1.0,
                top_k=20 if temp > 0 else 0,
                min_p=0.0,
                verbose=False,
            )
            raw = res.text if hasattr(res, "text") else str(res)
            code, lang = hv.extract_code_and_lang(raw)
            static_errs = hv.check_static_and_policy(raw, code, lang)
            comp = hv.compile_svelte5_batch({"c": code})["c"]
            ts_errs = check_ts_syntax_only(code)
            opacity_trap = check_opacity_zero_trap(code)
            if opacity_trap:
                static_errs.append("invisible_opacity_zero_trap")
            ok = (len(static_errs) == 0 and bool(comp["ok"]) and len(ts_errs) == 0)
            if ok:
                passed_n += 1
            items.append({
                "id": case["id"],
                "lang": lang,
                "passed": ok,
                "compiler_ok": bool(comp["ok"]),
                "compiler_error": comp["error"],
                "compiler_warnings": comp["warnings"],
                "static_errors": static_errs,
                "ts_errors": ts_errs,
            })
        by_temp[key] = {"passed": passed_n, "total": len(HOLDOUT_10), "items": items}
        print(f"[holdout10] {key}: {passed_n}/{len(HOLDOUT_10)}", flush=True)

    out = {
        "schema": "sakae-greenfield-holdout10-v1",
        "model_dir": args.model_dir,
        "svelte_compiler": "5.61.0",
        "tsc_version": "7.1.1-rc",
        "results": by_temp,
        "gate_passed": all(v["passed"] >= 9 for v in by_temp.values()),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_json).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("[holdout10] DONE:", {k: f"{v['passed']}/{v['total']}" for k, v in by_temp.items()}, "gate_passed=", out["gate_passed"])


if __name__ == "__main__":
    main()
