#!/usr/bin/env python3
"""3-Seed Real `svelte@5.61.0` Compiler Stability Probe for Sakae Small MLX6 Models.

Evaluates 3 unhinted Svelte 5.61.0 component prompts (+ 1 hinted control):
  - `no_think_t0`: enable_thinking=False, temp=0.0 (target 3/3)
  - `think_t0`:    enable_thinking=True,  temp=0.0 (target 3/3)
  - `think_t1`:    enable_thinking=True,  temp=1.0, top_p=0.95, top_k=20 across 3 seeds
                   `[20261211, 20261212, 20261213]` (target >= 8/9 unhinted both_passed)

Verifies BOTH static rules (`export_sakae_small_mlx6.verify_svelte5_snippet`) AND real local
`svelte@5.61.0` (`svelte/compiler`, `runes: true`).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def verify_svelte5_snippet(code: str) -> list[str]:
    """Structural & syntax verification for generated Svelte 5.61 code."""
    errs: list[str] = []
    if not code.strip():
        return ["empty_svelte_output"]
    if re.search(r"\{#each\b[^}]*\bof\b", code):
        errs.append("invalid_svelte_each_of_syntax")
    for pat, label in (
        (r"\bexport\s+let\b", "svelte4_export_let"),
        (r"(?m)^\s*\$:\s", "svelte4_reactive_label"),
        (r"\bon:[a-z]+\s*=", "svelte4_on_directive"),
        (r"<slot\b", "svelte4_slot"),
        (r"\bcreateEventDispatcher\b", "svelte4_dispatcher"),
        (r"\bimport\s*\{[^}]*\$(?:state|derived|effect|props|bindable|inspect|host)\b[^}]*\}\s*from\s*['\"]svelte['\"]", "svelte5_invalid_rune_import"),
        (r"\b(?:let|const|var)\s+\$[a-zA-Z_]\w*\s*=\s*\$(?:state|derived|props|bindable)\b", "svelte5_invalid_dollar_prefixed_rune_var"),
        (r"(?:^|[>;\n])\s*\$(?:state|derived)\s*\([^)]*(?::\s*[a-zA-Z]|=(?!=))", "svelte5_invalid_statement_rune_call"),
        (r"\btailwindcss\b|@tailwindcss/vite|\blucide-svelte\b|\bclsx\b|\btailwind-merge\b|\bpostcss\b|\bautoprefixer\b", "policy_leak_banned_pkg"),
        (r"\b(?:npm\s+(?:install|i|run|create|exec|ci)|npx\s+|yarn\s+(?:add|install|dev|create)|bun\s+(?:add|install|run|x|create))\b", "banned_pkg_manager_cli"),
        (r"['\"](?:\$app/environment|\$app/stores|\$env/|(?:\$lib|\$components)/)", "legacy_sveltekit_or_alias"),
        (r"\bsvelte\.config\.(?:js|ts|mjs|cjs)\b|\{@const\s+", "legacy_svelte_config_or_at_const"),
        (r"\bimport\s*\{[^}]*\b(?:IntersectionObserver|useOnIntersection|createSignal|createEffect|PageServerLoad)\b[^}]*\}\s*from\s*['\"]@sveltejs/kit['\"]", "hallucinated_sveltekit_export"),
        (r"\bconst\s*\[\s*[a-zA-Z_]\w*\s*,\s*set[A-Z]\w*\s*\]\s*=\s*\$state\b", "react_usestate_destructure_on_rune"),
        (r"\bcreateSignal\s*\(|\$state\.update\s*\(", "invalid_solid_or_state_update"),
        (r"<(?:div|section|span|p|a|button|header|footer|main|article|aside|nav|ul|li|canvas|h[1-6])\b[^>]*/>", "element_invalid_self_closing_tag"),
        (r"https?://[^\s'\"<>]+", "external_cdn_url"),
    ):
        if re.search(pat, code):
            errs.append(label)
    for blk in ("each", "if", "await", "key", "snippet"):
        opens = len(re.findall(rf"\{{#{blk}\b", code))
        closes = len(re.findall(rf"\{{/{blk}\}}", code))
        if opens != closes:
            errs.append(f"unbalanced_svelte_block_{blk}:{opens}!={closes}")
    if "<script" not in code or ("$state" not in code and "$props" not in code and "$derived" not in code):
        errs.append("missing_svelte5_runes_script")
    return errs

WEB_SANDBOX_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
NODE_BIN = str(Path.home() / ".local/share/vite-plus/bin/node")
THINK_T1_SEEDS = [20261211, 20261212, 20261213]

PROBES: list[dict[str, Any]] = [
    {
        "probe_id": "inline_smoke_svelte5_counter",
        "hinted": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Output ONLY a concise, valid Svelte 5.61.0 component using Runes (`$props`, `$state`, `$derived`), "
                    "native `onclick`, keyed `{#each ... as ...}`, and scoped Vanilla CSS."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Write a Svelte 5.61.0 component for an Observatory Dome shutter counter showing count, "
                    "doubled count, increment/reset buttons, and a keyed list of 2 shutter presets."
                ),
            },
        ],
    },
    {
        "probe_id": "export_smoke_svelte5_incidents",
        "hinted": False,
        "messages": [
            {
                "role": "system",
                "content": "You are Sakae Small, a senior frontend systems engineer building production Svelte 5.61.0 components with modern Vanilla CSS.",
            },
            {
                "role": "user",
                "content": (
                    "Write a concise Svelte 5.61.0 component rendering a keyed list of incidents (`id`, `title`, `severity`) "
                    "with `$state`, a `$derived` critical count, and a button to toggle severity, styled with scoped Vanilla CSS."
                ),
            },
        ],
    },
    {
        "probe_id": "meridian_workorder_tracker",
        "hinted": False,
        "messages": [
            {
                "role": "system",
                "content": "You are a staff UI engineer. Author clean, accessible Svelte 5.61.0 components using TypeScript and scoped Vanilla CSS.",
            },
            {
                "role": "user",
                "content": (
                    "Build a Svelte 5.61.0 Workorder Tracker component with a validated form to add workorders (`title`, `priority` 1..5), "
                    "a `$derived` count of high-priority items, a keyed `{#each}` list, and scoped Vanilla CSS."
                ),
            },
        ],
    },
    {
        "probe_id": "v4_hinted_control_counter",
        "hinted": True,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are Sakae Small, a Svelte 5.61.0 Runes and Vanilla CSS engineer. "
                    "Never import runes from 'svelte', never `$`-prefix rune variable names, and avoid legacy Svelte 4 syntax."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Write a Svelte 5.61.0 component for an Observatory Dome shutter counter with `$props()`, `$state`, `$derived`, "
                    "native `onclick` buttons, and scoped Vanilla CSS."
                ),
            },
        ],
    },
]

CODE_FENCE_RE = re.compile(r"```(?:svelte|html)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_svelte_code(raw: str) -> str:
    txt = raw
    if "</think>" in txt:
        txt = txt.split("</think>", 1)[1]
    m = CODE_FENCE_RE.search(txt)
    if m:
        return m.group(1).strip()
    return txt.strip()


def compile_svelte_560(code: str, probe_id: str) -> dict[str, Any]:
    if not code.strip():
        return {"ran": True, "passed": False, "warnings": [], "error": "empty_code"}
    js = (
        "import fs from 'node:fs';\n"
        "import { compile } from 'svelte/compiler';\n"
        "const src = fs.readFileSync(0, 'utf8');\n"
        "try {\n"
        f"  const r = compile(src, {{ filename: {json.dumps(probe_id + '.svelte')}, generate: 'client', runes: true }});\n"
        "  const warns = (r.warnings || []).map(w => w.code);\n"
        "  console.log(JSON.stringify({ ran: true, passed: warns.length === 0, warnings: warns, error: warns.length ? ('warnings:' + warns.join(',')) : null }));\n"
        "} catch (e) {\n"
        "  console.log(JSON.stringify({ ran: true, passed: false, warnings: [], error: String(e && e.message ? e.message : e) }));\n"
        "}\n"
    )
    env = dict(os.environ)
    env["PATH"] = f"{Path.home() / '.local/share/vite-plus/bin'}:{env.get('PATH', '')}"
    p = subprocess.run(
        [NODE_BIN, "--input-type=module", "-e", js],
        cwd=str(WEB_SANDBOX_DIR),
        env=env,
        input=code,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if p.returncode != 0 or not p.stdout.strip():
        return {"ran": True, "passed": False, "warnings": [], "error": (p.stderr or p.stdout).strip()[:400]}
    return json.loads(p.stdout.strip().splitlines()[-1])


def run_mode(
    model: Any,
    processor: Any,
    config: Any,
    *,
    enable_thinking: bool,
    temperature: float,
    max_tokens: int,
    seed: int,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for pr in PROBES:
        import mlx.core as mx
        from mlx_vlm import generate
        mx.random.seed(seed)
        tok = processor.tokenizer
        prompt = tok.apply_chat_template(
            pr["messages"],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=enable_thinking,
        )
        gen_kwargs: dict[str, Any] = {
            "max_tokens": max_tokens,
            "temperature": temperature,
            "verbose": False,
        }
        if temperature > 0.0:
            gen_kwargs["top_p"] = 0.95
            gen_kwargs["top_k"] = 20
            gen_kwargs["min_p"] = 0.0
        res = generate(model, processor, prompt, **gen_kwargs)
        raw_text = res.text if hasattr(res, "text") else str(res)
        code = extract_svelte_code(raw_text)
        static_errs = verify_svelte5_snippet(code)
        comp = compile_svelte_560(code, pr["probe_id"])
        both_ok = (len(static_errs) == 0) and bool(comp.get("passed"))
        out.append({
            "probe_id": pr["probe_id"],
            "hinted": pr["hinted"],
            "enable_thinking": enable_thinking,
            "temperature": temperature,
            "seed": seed,
            "static_passed": len(static_errs) == 0,
            "static_errors": static_errs,
            "compiler": comp,
            "both_passed": both_ok,
            "code_preview": code[:450],
            "raw_len": len(raw_text),
        })
        mx.clear_cache()
    return out


def summarize_mode(rows: list[dict[str, Any]]) -> dict[str, Any]:
    unh = [r for r in rows if not r["hinted"]]
    hnt = [r for r in rows if r["hinted"]]
    return {
        "unhinted_static_passed": f"{sum(r['static_passed'] for r in unh)}/{len(unh)}",
        "unhinted_compiler_passed": f"{sum(r['compiler']['passed'] for r in unh)}/{len(unh)}",
        "unhinted_both_passed": f"{sum(r['both_passed'] for r in unh)}/{len(unh)}",
        "unhinted_both_count": sum(1 for r in unh if r["both_passed"]),
        "hinted_control_both_passed": f"{sum(r['both_passed'] for r in hnt)}/{len(hnt)}",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()

    t0 = time.perf_counter()
    import mlx.core as mx
    from mlx_vlm import load
    mx.set_cache_limit(1 << 30)
    model, processor = load(str(args.model_dir))
    config = getattr(model, "config", None)

    results: dict[str, list[dict[str, Any]]] = {}
    results["no_think_t0"] = run_mode(model, processor, config, enable_thinking=False, temperature=0.0, max_tokens=1536, seed=20261211)
    results["think_t0"] = run_mode(model, processor, config, enable_thinking=True, temperature=0.0, max_tokens=4096, seed=20261211)
    for idx, sd in enumerate(THINK_T1_SEEDS):
        key = "think_t1" if idx == 0 else f"think_t1_seed_{sd}"
        results[key] = run_mode(model, processor, config, enable_thinking=True, temperature=1.0, max_tokens=4096, seed=sd)

    summary = {k: summarize_mode(v) for k, v in results.items()}
    t1_keys = ["think_t1"] + [f"think_t1_seed_{sd}" for sd in THINK_T1_SEEDS[1:]]
    t1_counts = [summary[k]["unhinted_both_count"] for k in t1_keys]
    t1_total_passed = sum(t1_counts)
    t1_total_cases = 3 * len(THINK_T1_SEEDS)

    gate_passed = (
        summary["no_think_t0"]["unhinted_both_count"] == 3
        and summary["think_t0"]["unhinted_both_count"] == 3
        and t1_total_passed >= 8
    )

    doc = {
        "model_dir": str(args.model_dir),
        "svelte_compiler_version": "5.61.0",
        "think_t1_seeds": THINK_T1_SEEDS,
        "think_t1_multi_seed_summary": {
            "seeds_tested": len(THINK_T1_SEEDS),
            "per_seed_unhinted_both_passed": {k: summary[k]["unhinted_both_passed"] for k in t1_keys},
            "total_unhinted_passed": f"{t1_total_passed}/{t1_total_cases}",
            "total_unhinted_passed_count": t1_total_passed,
            "mean_unhinted_passed": round(t1_total_passed / len(THINK_T1_SEEDS), 3),
            "gate_ge_8_of_9_passed": t1_total_passed >= 8,
        },
        "v6_svelte5_gate_passed": gate_passed,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "summary": summary,
        "results": results,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "v6_svelte5_gate_passed": gate_passed,
                "no_think_t0": summary["no_think_t0"]["unhinted_both_passed"],
                "think_t0": summary["think_t0"]["unhinted_both_passed"],
                "think_t1_3seed": f"{t1_total_passed}/{t1_total_cases}",
                "per_seed": {k: summary[k]["unhinted_both_passed"] for k in t1_keys},
                "elapsed_seconds": doc["elapsed_seconds"],
            },
            indent=2,
        ),
        flush=True,
    )
    return 0 if gate_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
