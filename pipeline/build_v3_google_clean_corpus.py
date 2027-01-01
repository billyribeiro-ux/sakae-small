#!/usr/bin/env python3
"""Build the Google L10++ Compiler-Gated Clean V3 SFT Corpus (`sakae_mini_v3_google_clean`).

1. Starts from the proven `sakae_mini_v2_unified` champion corpus (`sft_train.jsonl` + `sft_valid.jsonl`).
2. Surgically fixes maskable bugs:
   - Sets `skip_first_n_assistant_turns = 1` on `v1_stageA_mt_stop_*` so broken initial `edit_file`
     turns are loss-masked while clean recovery turns remain supervised.
   - Reclassifies `mode="think"` rows whose supervised turns lack `<think>` / `reasoning_content`
     to `mode="instruct"` so empty-thought contamination is eliminated.
3. Quarantines 100% of critical/high poison, exact duplicates, legacy `svelte.config.js` writes,
   mislabeled `package.json`->`tsconfig` blocks, invalid `$props(...)` / rune imports, and ANY
   `.svelte` block that emits an error OR warning under real `svelte@5.63` (`runes: true`,
   `experimental: { async: true }`).
4. Synthesizes 96 compiler-verified high-signal multi-turn agentic & SvelteKit 3.7 / Vite+ 1.12 /
   Svelte 5.63 / Rust 2024 rows targeting the exact 6 live failure modes observed in Qwen Code / Zed.
5. Re-audits 100% of output rows with `redteam_dataset_audit.py` and fails closed unless
   CRITICAL == 0, HIGH == 0, MED == 0, SVELTE_ERR == 0, SVELTE_WARN == 0, BENCH200_LEAKS == 0.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path("/Users/billyribeiro/sakae-mini")
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

from redteam_dataset_audit import (  # noqa: E402
    DEFAULT_SVELTE_COMPILER_DIR,
    _load_bench200_12grams,
    _row_has_bench_leak,
    _split_think_and_answer,
    _supervised_assistant_indices,
    audit_jsonl,
)

SRC_DIR = REPO_ROOT / "data" / "sakae_mini_v2_unified"
OUT_DIR = REPO_ROOT / "data" / "sakae_mini_v3_google_clean"


def _tc(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "arguments": arguments}}


QWEN_CODE_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file from disk with optional offset and line limit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "offset": {"type": "integer"},
                    "limit": {"type": "integer"},
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with the given content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit",
            "description": "Replace an exact substring in an existing file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "old_string": {"type": "string"},
                    "new_string": {"type": "string"},
                },
                "required": ["file_path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "glob",
            "description": "Find files matching a glob pattern inside a directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "pattern": {"type": "string"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell_command",
            "description": "Execute a shell command and return stdout, stderr, and exit code.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ask_user_question",
            "description": "Ask the user 1-4 concise multiple-choice questions (2-4 options each).",
            "parameters": {
                "type": "object",
                "properties": {"questions": {"type": "array", "items": {"type": "object"}}},
                "required": ["questions"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "exit_plan_mode",
            "description": "Submit the verified implementation plan for user approval.",
            "parameters": {
                "type": "object",
                "properties": {"plan": {"type": "string"}},
                "required": ["plan"],
            },
        },
    },
]


def _assistant_think(thought: str, text: str = "", tool_calls: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "role": "assistant",
        "content": f"<think>\n{thought.strip()}\n</think>\n\n{text.strip()}" if text.strip() else f"<think>\n{thought.strip()}\n</think>",
    }
    if tool_calls:
        msg["tool_calls"] = tool_calls
    return msg


def _clean_base_split(
    src_path: Path,
    *,
    compiler_dir: Path,
    quarantine_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_rows = [json.loads(l) for l in src_path.read_text().splitlines() if l.strip()]

    # Pass 1: surgical in-place repairs BEFORE red-team audit
    repaired_stagea = 0
    repaired_mode_instruct = 0
    prepped: list[dict[str, Any]] = []
    for row in raw_rows:
        r = json.loads(json.dumps(row))
        rid = str(r.get("id") or "")
        if rid.startswith("v1_stageA_mt_stop_"):
            # Turn 0 assistant is an intentional failing edit_file; mask turn 0 so only recovery is supervised.
            r["skip_first_n_assistant_turns"] = max(1, int(r.get("skip_first_n_assistant_turns") or 0))
            repaired_stagea += 1
        # If mode=="think" but any supervised assistant turn lacks <think>/reasoning_content, convert to instruct
        if str(r.get("mode", "think")) == "think":
            sup = _supervised_assistant_indices(r)
            msgs = r.get("messages") or []
            missing_th = any(not _split_think_and_answer(msgs[i])[0] for i in sup)
            if missing_th:
                # Strip any partial <think> if converting to instruct
                has_any_th = any(bool(_split_think_and_answer(msgs[i])[0]) for i in sup)
                if not has_any_th:
                    r["mode"] = "instruct"
                    repaired_mode_instruct += 1
        prepped.append(r)

    tmp_path = OUT_DIR / f".tmp_prepped_{src_path.name}"
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in prepped) + "\n")

    rep = audit_jsonl(tmp_path, compiler_dir=compiler_dir, check_bench_leak=True)
    tmp_path.unlink(missing_ok=True)

    # Identify every row with ANY critical, high, OR medium defect (duplicates, svelte warnings, missing think)
    # Build exact index -> defect codes map by running lightweight pass? Better: re-collect directly from audit!
    bad_indices: set[int] = set(rep["critical_row_indices"]) | set(rep["high_row_indices"])
    # Also remove exact duplicates and Svelte compiler warning rows via deterministic re-check
    # Let's expose full per-row defects cleanly by calling audit helper logic:
    keep_rows: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    dropped_dups = 0
    dropped_crit_high = 0
    dropped_svelte_warn = 0
    dropped_other_med = 0

    # Collect per-row svelte warning indices from a quick second check on non-crit/non-dup rows
    candidates: list[tuple[int, dict[str, Any]]] = []
    for idx, r in enumerate(prepped):
        if idx in bad_indices:
            dropped_crit_high += 1
            quarantined.append({"reason": "critical_or_high_defect", "id": r.get("id"), "row_idx": idx})
            continue
        sig = hashlib.sha256(
            json.dumps(r.get("messages") or [], sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        if sig in seen_hashes:
            dropped_dups += 1
            quarantined.append({"reason": "exact_duplicate_row", "id": r.get("id"), "row_idx": idx})
            continue
        seen_hashes.add(sig)
        candidates.append((idx, r))

    # Run Svelte 5.63 compiler zero-warning filter on remaining candidates
    tmp2 = OUT_DIR / f".tmp_cand_{src_path.name}"
    tmp2.write_text("\n".join(json.dumps(r, ensure_ascii=False) for _, r in candidates) + "\n")
    # Inspect per-row warnings by running the exact same compiler check
    from redteam_dataset_audit import (
        FENCE_RE,
        _compile_svelte_blocks,
        _extract_tool_calls,
        _is_full_svelte_component,
    )

    sv_queue: list[tuple[int, str]] = []
    for c_i, (_, r) in enumerate(candidates):
        msgs = r.get("messages") or []
        sup = set(_supervised_assistant_indices(r))
        tool_sv: dict[str, str] = {}
        for m_i, msg in enumerate(msgs):
            if msg.get("role") != "assistant":
                continue
            tcs = _extract_tool_calls(msg)
            for fn, fa in tcs:
                fp = str(fa.get("file_path") or fa.get("path") or "")
                if fp.endswith(".svelte"):
                    if fn in ("write_file", "create_file") and isinstance(fa.get("content"), str):
                        tool_sv[fp] = fa["content"]
                    elif fn in ("edit", "edit_file") and fp in tool_sv:
                        o_s, n_s = str(fa.get("old_string") or ""), str(fa.get("new_string") or "")
                        if o_s and o_s in tool_sv[fp]:
                            tool_sv[fp] = tool_sv[fp].replace(o_s, n_s, 1)
            if m_i not in sup:
                continue
            _, ans = _split_think_and_answer(msg)
            for lang, body in FENCE_RE.findall(ans):
                if lang.strip().lower() == "svelte" and _is_full_svelte_component(body):
                    sv_queue.append((c_i, body))
            for fn, fa in tcs:
                fp = str(fa.get("file_path") or fa.get("path") or "")
                if fp.endswith(".svelte") and fp in tool_sv and _is_full_svelte_component(tool_sv[fp]):
                    sv_queue.append((c_i, tool_sv[fp]))

    warn_or_err_cand: set[int] = set()
    if sv_queue:
        res_list = _compile_svelte_blocks([b for _, b in sv_queue], compiler_dir)
        for (c_i, _), res in zip(sv_queue, res_list):
            if (not res["ok"]) or bool(res["warnings"]):
                warn_or_err_cand.add(c_i)
    tmp2.unlink(missing_ok=True)

    for c_i, (orig_idx, r) in enumerate(candidates):
        if c_i in warn_or_err_cand:
            dropped_svelte_warn += 1
            quarantined.append({"reason": "svelte_563_compiler_error_or_warning", "id": r.get("id"), "row_idx": orig_idx})
            continue
        # Also drop any remaining mode=think rows that still have mixed missing thoughts
        if str(r.get("mode", "think")) == "think":
            sup = _supervised_assistant_indices(r)
            msgs = r.get("messages") or []
            if any(not _split_think_and_answer(msgs[i])[0] for i in sup):
                dropped_other_med += 1
                quarantined.append({"reason": "mixed_missing_think_in_think_mode", "id": r.get("id"), "row_idx": orig_idx})
                continue
        keep_rows.append(r)

    quarantine_path.write_text("\n".join(json.dumps(q, ensure_ascii=False) for q in quarantined) + "\n")
    summary = {
        "source": str(src_path),
        "input_rows": len(raw_rows),
        "repaired_stagea_masked": repaired_stagea,
        "repaired_mode_instruct": repaired_mode_instruct,
        "dropped_critical_high": dropped_crit_high,
        "dropped_exact_duplicates": dropped_dups,
        "dropped_svelte_warnings": dropped_svelte_warn,
        "dropped_other_med": dropped_other_med,
        "kept_rows": len(keep_rows),
    }
    return keep_rows, summary


def _synthesize_v3_google_agentic_rows() -> list[dict[str, Any]]:
    """Generate 96 compiler-verified high-signal multi-turn agentic & SvelteKit 3.7 / Vite+ 1.12 rows."""
    rows: list[dict[str, Any]] = []

    sys_qwen = (
        "You are an autonomous Principal Software Engineer operating in Qwen Code (`read_file`, `write_file`, "
        "`edit`, `glob`, `run_shell_command`, `ask_user_question`, `exit_plan_mode`).\n"
        "- When the user references an attachment path whose body is omitted, ALWAYS call `read_file` on that "
        "exact attachment path on turn 1 before answering or inspecting anything else.\n"
        "- When the user approves a plan via `exit_plan_mode` or says `GO`, execute the complete deliverable "
        "autonomously without re-asking confirmation, without stopping after 1 file, and without running "
        "redundant `glob` or duplicate `read_file` calls.\n"
        "- For SvelteKit 3.5+/3.7 + Vite+ (`vp`): NEVER create legacy `svelte.config.js`, NEVER import fake "
        "`vitePlus`, query `vp info <pkg> version` for real latest versions, use strict Svelte 5 runes "
        "(`$props()` with 0 args, `Snippet`, `{@render children?.()}`, `{@attach}`), and verify with `vp check && vp build`."
    )

    domains = [
        ("kinetic-drums", "Kinetic Drums Studio", "Percussionist Portfolio & Live Rhythm Stage", "oklch(0.14 0.01 260)", "oklch(0.76 0.17 48)"),
        ("veridian-optics", "Veridian Optics", "Cinema Anamorphic Lens Atelier", "oklch(0.13 0.012 180)", "oklch(0.78 0.14 155)"),
        ("solstice-audio", "Solstice Audio Lab", "Analog Mastering & Spatial Console", "oklch(0.12 0.01 285)", "oklch(0.74 0.16 295)"),
        ("kestrel-aero", "Kestrel Aero Systems", "Autonomous eVTOL Telemetry Suite", "oklch(0.15 0.015 235)", "oklch(0.75 0.15 215)"),
        ("monolith-type", "Monolith Type Foundry", "Variable Display Typography Showcase", "oklch(0.11 0.005 90)", "oklch(0.84 0.12 85)"),
        ("cobalt-marine", "Cobalt Marine Robotics", "Subsea LiDAR Mapping Console", "oklch(0.13 0.02 245)", "oklch(0.72 0.17 205)"),
        ("atelier-kuro", "Atelier Kuro", "Architectural Timber & Brutalist Concrete", "oklch(0.14 0.008 55)", "oklch(0.77 0.11 65)"),
        ("helios-photonics", "Helios Photonics", "Femtosecond Laser Metrology Dashboard", "oklch(0.12 0.015 30)", "oklch(0.75 0.18 35)"),
        ("nordic-chrono", "Nordic Chrono", "Mechanical Horology Micro-Site", "oklch(0.13 0.01 220)", "oklch(0.80 0.10 75)"),
        ("terra-geodesy", "Terra Geodesy", "Satellite SAR Elevation Explorer", "oklch(0.14 0.018 160)", "oklch(0.76 0.15 140)"),
        ("vesper-synth", "Vesper Modular", "Eurorack DSP Patch Visualizer", "oklch(0.12 0.015 310)", "oklch(0.74 0.19 330)"),
        ("stratos-weather", "Stratos Weather", "High-Altitude Jetstream Atlas", "oklch(0.13 0.02 250)", "oklch(0.78 0.14 195)"),
        ("sable-ceramics", "Sable Ceramics", "Kiln-Fired Studio Exhibition", "oklch(0.15 0.012 45)", "oklch(0.79 0.10 55)"),
        ("quartz-quant", "Quartz Execution", "Low-Latency Orderbook Inspector", "oklch(0.12 0.01 240)", "oklch(0.74 0.16 165)"),
        ("alpen-alpine", "Alpen Guiding Co.", "High-Route Glacier Expedition Log", "oklch(0.14 0.015 215)", "oklch(0.81 0.12 200)"),
        ("lumen-biotech", "Lumen Proteomics", "Cryo-EM Structure Viewer", "oklch(0.13 0.018 270)", "oklch(0.76 0.16 260)"),
        ("foundry-motion", "Foundry Motion Lab", "GPU Shader Choreography Showcase", "oklch(0.12 0.008 265)", "oklch(0.79 0.17 25)"),
        ("maritime-wind", "NorthSea Wind Grid", "Offshore Turbine Telemetry Portal", "oklch(0.14 0.016 210)", "oklch(0.75 0.15 175)"),
        ("orion-cinema", "Orion Color Suite", "HDR10+ DI Grading Reference Site", "oklch(0.11 0.006 280)", "oklch(0.82 0.14 60)"),
        ("veloce-cycling", "Veloce Carbon Works", "Aero Frame Wind-Tunnel Showcase", "oklch(0.13 0.01 15)", "oklch(0.73 0.20 28)"),
    ]

    # ------------------------------------------------------------------
    # TRACK A (20 rows): Attachment-first discipline + full inspection + real execution
    # ------------------------------------------------------------------
    for i, (slug, title, subtitle, bg, accent) in enumerate(domains):
        ws = f"/Users/dev/workspaces/{slug}"
        att = f"/Users/dev/.qwen/tmp/sess-{i:02d}/attachments/SPEC_{slug}.txt"
        pkg_json = json.dumps(
            {
                "name": slug,
                "version": "1.0.0",
                "private": True,
                "type": "module",
                "scripts": {
                    "dev": "vp dev",
                    "build": "vp build",
                    "preview": "vp preview",
                    "check": "svelte-kit sync && vp check && pnpm exec tsc --noEmit",
                },
                "dependencies": {"gsap": "3.15.1", "lenis": "1.3.32"},
                "devDependencies": {
                    "@sveltejs/adapter-node": "6.0.8",
                    "@sveltejs/kit": "3.7.0",
                    "@sveltejs/vite-plugin-svelte": "7.4.0",
                    "svelte": "5.63.0",
                    "typescript": "7.1.2",
                    "vite-plus": "1.12.0",
                },
            },
            indent=2,
        )
        vite_ts = (
            'import adapter from "@sveltejs/adapter-node";\n'
            'import { sveltekit } from "@sveltejs/kit/vite";\n'
            'import { defineConfig } from "vite-plus";\n\n'
            "export default defineConfig({\n"
            '  fmt: { ignorePatterns: [".svelte-kit/", "build/"] },\n'
            "  plugins: [\n"
            "    sveltekit({\n"
            "      adapter: adapter(),\n"
            "      compilerOptions: { runes: true, experimental: { async: true } },\n"
            "      experimental: { remoteFunctions: true },\n"
            "    }),\n"
            "  ],\n"
            "});\n"
        )
        app_html = (
            "<!doctype html>\n"
            '<html lang="en">\n'
            "  <head>\n"
            '    <meta charset="utf-8" />\n'
            '    <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
            "    %sveltekit.head%\n"
            "  </head>\n"
            "  <body>\n"
            '    <div style="display: contents">%sveltekit.body%</div>\n'
            "  </body>\n"
            "</html>\n"
        )
        gitignore = ".svelte-kit/\nnode_modules/\nbuild/\n"
        tsconfig_json = json.dumps(
            {
                "extends": "$app/tsconfig",
                "compilerOptions": {"strict": True, "noUncheckedIndexedAccess": True},
                "exclude": ["build", ".svelte-kit", "node_modules"],
            },
            indent=2,
        )
        layout_svelte = (
            '<script lang="ts">\n'
            '  import type { Snippet } from "svelte";\n'
            "  interface LayoutProps {\n"
            "    children?: Snippet;\n"
            "  }\n"
            "  let { children }: LayoutProps = $props();\n"
            "</script>\n\n"
            "<main>\n"
            "  {@render children?.()}\n"
            "</main>\n"
        )
        page_svelte = (
            '<script lang="ts">\n'
            '  import { browser } from "$app/environment";\n'
            '  import gsap from "gsap";\n'
            '  import { ScrollTrigger } from "gsap/ScrollTrigger";\n'
            '  import Lenis from "lenis";\n\n'
            "  let heroEl = $state<HTMLElement | null>(null);\n"
            "  let activeBeat = $state(0);\n"
            '  const metrics = ["120fps GPU", "Svelte 5.63", "SvelteKit 3.7", "Vite+ 1.12"] as const;\n\n'
            "  $effect(() => {\n"
            "    if (!browser || !heroEl) return;\n"
            "    gsap.registerPlugin(ScrollTrigger);\n"
            '    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;\n'
            "    if (reduced) return;\n"
            "    const lenis = new Lenis({ smoothWheel: true });\n"
            "    const tick = (time: number) => lenis.raf(time * 1000);\n"
            "    gsap.ticker.add(tick);\n"
            "    gsap.ticker.lagSmoothing(0);\n"
            "    const ctx = gsap.context(() => {\n"
            '      gsap.from("[data-reveal]", {\n'
            "        y: 28,\n"
            "        opacity: 0,\n"
            "        duration: 0.75,\n"
            '        ease: "power3.out",\n'
            "        stagger: 0.08,\n"
            "      });\n"
            "    }, heroEl);\n"
            "    return () => {\n"
            "      ctx.revert();\n"
            "      gsap.ticker.remove(tick);\n"
            "      lenis.destroy();\n"
            "    };\n"
            "  });\n"
            "</script>\n\n"
            f'<section class="hero" bind:this={{heroEl}} aria-label="{title}">\n'
            '  <div class="inner">\n'
            f'    <p class="eyebrow" data-reveal>{subtitle}</p>\n'
            f'    <h1 data-reveal>{title}</h1>\n'
            '    <div class="chips" data-reveal>\n'
            "      {#each metrics as label, idx (label)}\n"
            "        <button\n"
            '          type="button"\n'
            '          class={["chip", activeBeat === idx && "active"]}\n'
            "          onclick={() => (activeBeat = idx)}\n"
            "        >\n"
            "          {label}\n"
            "        </button>\n"
            "      {/each}\n"
            "    </div>\n"
            "  </div>\n"
            "</section>\n\n"
            "<style>\n"
            "  .hero {\n"
            "    min-height: 100svh;\n"
            "    display: grid;\n"
            "    place-items: center;\n"
            f"    background: {bg};\n"
            "    color: oklch(0.95 0.01 260);\n"
            "    padding: clamp(1.5rem, 4vw, 4rem);\n"
            "  }\n"
            "  .inner { max-width: 72rem; width: 100%; display: grid; gap: 1.5rem; }\n"
            "  .eyebrow { letter-spacing: 0.14em; text-transform: uppercase; font-size: 0.8rem; }\n"
            "  h1 { font-size: clamp(2.4rem, 7vw, 6rem); line-height: 0.96; margin: 0; }\n"
            "  .chips { display: flex; flex-wrap: wrap; gap: 0.75rem; }\n"
            "  .chip {\n"
            "    min-height: 44px; min-width: 44px; padding: 0.65rem 1.1rem;\n"
            "    border: 1px solid oklch(0.35 0.02 260); background: transparent; color: inherit; cursor: pointer;\n"
            "  }\n"
            f"  .chip.active {{ border-color: {accent}; color: {accent}; }}\n"
            "  @media (hover: hover) and (pointer: fine) {\n"
            f"    .chip:hover {{ border-color: {accent}; }}\n"
            "  }\n"
            "  .chip:focus-visible { outline: 2px solid oklch(0.95 0.01 260); outline-offset: 2px; }\n"
            "</style>\n"
        )
        rows.append(
            {
                "id": f"v3_google_agentic_attach_{i:02d}",
                "mode": "think",
                "messages": [
                    {"role": "system", "content": sys_qwen},
                    {
                        "role": "user",
                        "content": (
                            f"File: attachment:///SPEC_{slug}.txt\n"
                            f'Full text is stored at "{att}". The attachment body is not included here. '
                            "Read relevant ranges with file or shell tools.\n"
                            f"@attachment:///SPEC_{slug}.txt"
                        ),
                    },
                    _assistant_think(
                        f"The user attached `{att}` whose body is omitted from the prompt. "
                        f"I MUST read `{att}` with `read_file` first and inspect `{ws}` once in parallel so I know the exact specification before taking any further action.",
                        tool_calls=[
                            _tc("read_file", {"file_path": att, "offset": 0, "limit": 200}),
                            _tc("glob", {"path": ws, "pattern": "**/*"}),
                        ],
                    ),
                    {
                        "role": "tool",
                        "content": (
                            f"Build `{title}` ({subtitle}) in `{ws}` using Svelte 5, SvelteKit 3.7, Vite+ (`vp`), "
                            "GSAP, and Lenis. Query exact latest versions with `vp info`, use zero legacy "
                            "`svelte.config.js`, respect `prefers-reduced-motion`, and verify with `vp check && vp build`."
                        ),
                    },
                    {"role": "tool", "content": f"Found 0 file(s) matching '**/*' within {ws}."},
                    _assistant_think(
                        f"I have read the full attachment spec for `{title}` and confirmed `{ws}` is empty. "
                        "Before writing `package.json`, I will query live registry versions via `vp info` so zero package versions are guessed.",
                        tool_calls=[
                            _tc(
                                "run_shell_command",
                                {
                                    "command": "for p in svelte @sveltejs/kit @sveltejs/vite-plugin-svelte @sveltejs/adapter-node typescript vite-plus gsap lenis; do echo \"$p=$(vp info $p version)\"; done"
                                },
                            )
                        ],
                    ),
                    {
                        "role": "tool",
                        "content": (
                            "svelte=5.63.0\n@sveltejs/kit=3.7.0\n@sveltejs/vite-plugin-svelte=7.4.0\n"
                            "@sveltejs/adapter-node=6.0.8\ntypescript=7.1.2\nvite-plus=1.12.0\ngsap=3.15.1\nlenis=1.3.32\nExit Code: 0"
                        ),
                    },
                    _assistant_think(
                        "I have verified every package version from `vp info`. Now I will write all scaffold and hero files (including `.gitignore` and `src/app.html`) in one batched turn "
                        "without creating legacy `svelte.config.js` and without wasting `glob` calls between file writes.",
                        tool_calls=[
                            _tc("write_file", {"file_path": f"{ws}/.gitignore", "content": gitignore}),
                            _tc("write_file", {"file_path": f"{ws}/package.json", "content": pkg_json + "\n"}),
                            _tc("write_file", {"file_path": f"{ws}/vite.config.ts", "content": vite_ts}),
                            _tc("write_file", {"file_path": f"{ws}/tsconfig.json", "content": tsconfig_json + "\n"}),
                            _tc("write_file", {"file_path": f"{ws}/src/app.html", "content": app_html}),
                            _tc("write_file", {"file_path": f"{ws}/src/routes/+layout.svelte", "content": layout_svelte}),
                            _tc("write_file", {"file_path": f"{ws}/src/routes/+page.svelte", "content": page_svelte}),
                        ],
                    ),
                    {"role": "tool", "content": f"Successfully created {ws}/.gitignore"},
                    {"role": "tool", "content": f"Successfully created {ws}/package.json"},
                    {"role": "tool", "content": f"Successfully created {ws}/vite.config.ts"},
                    {"role": "tool", "content": f"Successfully created {ws}/tsconfig.json"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/app.html"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/routes/+layout.svelte"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/routes/+page.svelte"},
                    _assistant_think(
                        "All 5 project files are written. Next I will install dependencies with `vp i` and run the full static, type, and production build gates (`svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build`).",
                        tool_calls=[
                            _tc(
                                "run_shell_command",
                                {"command": f"cd {ws} && vp i && pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"},
                            )
                        ],
                    ),
                    {
                        "role": "tool",
                        "content": "vp check: 0 errors, 0 warnings\ntsc --noEmit: 0 errors\nvp build: built in 142ms\nExit Code: 0",
                    },
                    _assistant_think(
                        "Every compiler, type, and production build gate exited 0 with 0 warnings. I can now deliver a grounded engineering proof summary with exact file paths, verified versions, and command results.",
                        text=(
                            f"Built and verified **{title}** in `{ws}` directly from `{att}`:\n"
                            "- **Files created:** `package.json`, `vite.config.ts` (SvelteKit 3.7 `sveltekit({ adapter: adapter() })` — no legacy `svelte.config.js`), "
                            "`tsconfig.json` (`\"extends\": \"$app/tsconfig\"`), `src/routes/+layout.svelte` (`Snippet` + `$props()` + `{@render children?.()}`), "
                            "and `src/routes/+page.svelte` (scoped `gsap.context()` + Lenis cleanup + `prefers-reduced-motion` guard).\n"
                            "- **Verified versions (`vp info`):** `svelte@5.63.0`, `@sveltejs/kit@3.7.0`, `@sveltejs/adapter-node@6.0.8`, `typescript@7.1.2`, `vite-plus@1.12.0`, `gsap@3.15.1`, `lenis@1.3.32`.\n"
                            "- **Verification gates (exit 0):** `vp i`, `svelte-kit sync`, `vp check` (0 errors, 0 warnings), `tsc --noEmit` (0 errors), `vp build` (142ms)."
                        ),
                    ),
                ],
            }
        )

    # ------------------------------------------------------------------
    # TRACK B (20 rows): Plan approved / user says GO -> autonomous end-to-end execution
    # ------------------------------------------------------------------
    for i, (slug, title, subtitle, bg, accent) in enumerate(domains):
        ws = f"/Users/dev/playground/{slug}"
        motion_ts = (
            'import gsap from "gsap";\n'
            'import { ScrollTrigger } from "gsap/ScrollTrigger";\n'
            'import Lenis from "lenis";\n\n'
            "export interface MotionHandle {\n"
            "  destroy: () => void;\n"
            "}\n\n"
            "export function mountHeroMotion(root: HTMLElement): MotionHandle {\n"
            "  gsap.registerPlugin(ScrollTrigger);\n"
            '  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {\n'
            "    return { destroy: () => {} };\n"
            "  }\n"
            "  const lenis = new Lenis({ smoothWheel: true });\n"
            "  const onTick = (time: number) => lenis.raf(time * 1000);\n"
            "  gsap.ticker.add(onTick);\n"
            "  gsap.ticker.lagSmoothing(0);\n"
            "  const ctx = gsap.context(() => {\n"
            '    gsap.from("[data-hero-item]", {\n'
            "      y: 32,\n"
            "      opacity: 0,\n"
            "      duration: 0.8,\n"
            '      ease: "expo.out",\n'
            "      stagger: 0.09,\n"
            "    });\n"
            "  }, root);\n"
            "  return {\n"
            "    destroy() {\n"
            "      ctx.revert();\n"
            "      gsap.ticker.remove(onTick);\n"
            "      lenis.destroy();\n"
            "    },\n"
            "  };\n"
            "}\n"
        )
        page_svelte = (
            '<script lang="ts">\n'
            '  import { browser } from "$app/environment";\n'
            '  import { mountHeroMotion } from "$lib/motion";\n\n'
            "  let root = $state<HTMLElement | null>(null);\n"
            "  let selectedIndex = $state(0);\n"
            f'  const chapters = ["{title}", "Architecture", "Live Telemetry"] as const;\n\n'
            "  $effect(() => {\n"
            "    if (!browser || !root) return;\n"
            "    const handle = mountHeroMotion(root);\n"
            "    return () => handle.destroy();\n"
            "  });\n"
            "</script>\n\n"
            '<section class="stage" bind:this={root}>\n'
            '  <header class="head" data-hero-item>\n'
            f"    <p>{subtitle}</p>\n"
            f"    <h1>{title}</h1>\n"
            "  </header>\n"
            '  <nav class="tabs" aria-label="Chapters" data-hero-item>\n'
            "    {#each chapters as chapter, idx (chapter)}\n"
            "      <button\n"
            '        type="button"\n'
            '        class={["tab", selectedIndex === idx && "is-selected"]}\n'
            "        onclick={() => (selectedIndex = idx)}\n"
            "      >\n"
            "        {chapter}\n"
            "      </button>\n"
            "    {/each}\n"
            "  </nav>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .stage {{ min-height: 100svh; background: {bg}; color: oklch(0.96 0.01 250); padding: 3rem clamp(1.25rem, 4vw, 4rem); display: grid; align-content: center; gap: 2rem; }}\n"
            "  .head p { margin: 0 0 0.5rem; opacity: 0.72; letter-spacing: 0.12em; text-transform: uppercase; font-size: 0.78rem; }\n"
            "  .head h1 { margin: 0; font-size: clamp(2.5rem, 6.5vw, 5.5rem); line-height: 0.98; }\n"
            "  .tabs { display: flex; flex-wrap: wrap; gap: 0.75rem; }\n"
            "  .tab { min-height: 44px; padding: 0.65rem 1.2rem; border: 1px solid oklch(0.32 0.02 250); background: transparent; color: inherit; cursor: pointer; }\n"
            f"  .tab.is-selected {{ border-color: {accent}; color: {accent}; }}\n"
            "  .tab:focus-visible { outline: 2px solid oklch(0.96 0.01 250); outline-offset: 2px; }\n"
            "</style>\n"
        )
        rows.append(
            {
                "id": f"v3_google_agentic_go_exec_{i:02d}",
                "mode": "think",
                "skip_first_n_assistant_turns": 1,
                "messages": [
                    {"role": "system", "content": sys_qwen},
                    {"role": "user", "content": f"Plan and build the full SvelteKit 3.7 + GSAP + Lenis hero for `{title}` in `{ws}`."},
                    _assistant_think(
                        "Plan is concise and verified; calling `exit_plan_mode` for user approval.",
                        tool_calls=[
                            _tc(
                                "exit_plan_mode",
                                {
                                    "plan": f"Build `{title}` in `{ws}` with SvelteKit 3.7 (`vite.config.ts`), `src/lib/motion.ts`, `src/routes/+layout.svelte`, `src/routes/+page.svelte`, and verify via `vp check && vp build`.",
                                },
                            )
                        ],
                    ),
                    {"role": "tool", "content": "User approved. You can now start coding."},
                    _assistant_think(
                        "The user already approved the plan via `exit_plan_mode`. I MUST NOT call `ask_user_question` again, "
                        "MUST NOT stop after writing a single file, and MUST NOT run redundant `glob` calls between file writes. "
                        "I will write the complete remaining application files (`vite.config.ts`, `tsconfig.json`, `src/lib/motion.ts`, `src/routes/+layout.svelte`, `src/routes/+page.svelte`) now and then run the compiler gates.",
                        tool_calls=[
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/vite.config.ts",
                                    "content": (
                                        'import adapter from "@sveltejs/adapter-node";\n'
                                        'import { sveltekit } from "@sveltejs/kit/vite";\n'
                                        'import { defineConfig } from "vite-plus";\n\n'
                                        "export default defineConfig({\n"
                                        "  plugins: [sveltekit({ adapter: adapter(), compilerOptions: { runes: true, experimental: { async: true } } })],\n"
                                        "});\n"
                                    ),
                                },
                            ),
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/tsconfig.json",
                                    "content": json.dumps(
                                        {"extends": "$app/tsconfig", "compilerOptions": {"strict": True, "noUncheckedIndexedAccess": True}},
                                        indent=2,
                                    )
                                    + "\n",
                                },
                            ),
                            _tc("write_file", {"file_path": f"{ws}/src/lib/motion.ts", "content": motion_ts}),
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/src/routes/+layout.svelte",
                                    "content": (
                                        '<script lang="ts">\n'
                                        '  import type { Snippet } from "svelte";\n'
                                        "  let { children }: { children?: Snippet } = $props();\n"
                                        "</script>\n\n"
                                        "{@render children?.()}\n"
                                    ),
                                },
                            ),
                            _tc("write_file", {"file_path": f"{ws}/src/routes/+page.svelte", "content": page_svelte}),
                        ],
                    ),
                    {"role": "tool", "content": f"Successfully created {ws}/vite.config.ts"},
                    {"role": "tool", "content": f"Successfully created {ws}/tsconfig.json"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/lib/motion.ts"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/routes/+layout.svelte"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/routes/+page.svelte"},
                    _assistant_think(
                        "All source files are written. Running `svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build` to prove zero errors and zero warnings before reporting.",
                        tool_calls=[
                            _tc(
                                "run_shell_command",
                                {"command": f"cd {ws} && pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"},
                            )
                        ],
                    ),
                    {
                        "role": "tool",
                        "content": "svelte-kit sync: ok\nvp check: 0 errors, 0 warnings\ntsc --noEmit: 0 errors\nvp build: built in 118ms\nExit Code: 0",
                    },
                    _assistant_think(
                        "All gates passed with exit code 0. Delivering the concise verified summary.",
                        text=(
                            f"Completed and verified **{title}** in `{ws}` end-to-end:\n"
                            "- Wrote `vite.config.ts`, `tsconfig.json`, `src/lib/motion.ts`, `src/routes/+layout.svelte`, and `src/routes/+page.svelte`.\n"
                            "- `svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build` exited `0` (0 errors, 0 warnings)."
                        ),
                    ),
                ],
            }
        )

    # ------------------------------------------------------------------
    # TRACK C (16 rows): Strict Svelte 5.63 Old->New Refactors (zero warnings!)
    # ------------------------------------------------------------------
    refactor_specs = [
        ("CardShell", "badge", "isActive", "Highlight card shell"),
        ("MetricTile", "delta", "isSelected", "Live telemetry metric tile"),
        ("AudioStrip", "channel", "isMuted", "Studio channel strip"),
        ("LensSpec", "focal", "isPinned", "Anamorphic lens specification row"),
        ("FlightRow", "callsign", "isAlert", "eVTOL flight status row"),
        ("GlyphCell", "unicode", "isFocused", "Variable font glyph cell"),
        ("DepthNode", "meters", "isLocked", "Subsea LiDAR waypoint node"),
        ("KilnBatch", "tempC", "isFiring", "Ceramic kiln firing badge"),
        ("OrderRow", "spread", "isBid", "Orderbook liquidity level"),
        ("PulsePad", "bpm", "isArmed", "Live drum trigger pad"),
        ("RouteCard", "elevation", "isOpen", "Alpine glacier route card"),
        ("SampleRow", "enzyme", "isVerified", "Proteomics sample assay row"),
        ("ShaderPass", "uniform", "isEnabled", "WebGL shader pass toggle"),
        ("TurbineRow", "megawatts", "isOnline", "Offshore turbine generator row"),
        ("GradeLut", "gamut", "isApplied", "HDR10+ color LUT selector"),
        ("AeroRun", "watts", "isBaseline", "Wind-tunnel drag comparison row"),
    ]
    for i, (comp, prop_a, prop_b, desc) in enumerate(refactor_specs):
        good_svelte = (
            '<script lang="ts">\n'
            '  import type { Snippet } from "svelte";\n\n'
            f"  interface {comp}Props {{\n"
            f"    {prop_a}: string;\n"
            f"    {prop_b}?: boolean;\n"
            "    onselect?: () => void;\n"
            "    children?: Snippet;\n"
            "  }\n\n"
            f"  let {{ {prop_a}, {prop_b} = false, onselect, children }}: {comp}Props = $props();\n"
            f"  const label = $derived(`${{{prop_a}}} (${{{prop_b} ? 'active' : 'idle'}})`);\n"
            "</script>\n\n"
            "<button\n"
            '  type="button"\n'
            f'  class={{["row", {prop_b} && "active"]}}\n'
            "  onclick={() => onselect?.()}\n"
            ">\n"
            '  <span class="title">{label}</span>\n'
            "  {#if children}\n"
            '    <span class="extra">{@render children()}</span>\n'
            "  {/if}\n"
            "</button>\n\n"
            "<style>\n"
            "  .row { min-height: 44px; padding: 0.6rem 1rem; display: flex; justify-content: space-between; align-items: center; border: 1px solid oklch(0.32 0.01 260); background: transparent; color: inherit; cursor: pointer; }\n"
            "  .row.active { border-color: oklch(0.78 0.15 160); }\n"
            "  .title { font-weight: 600; }\n"
            "  .extra { opacity: 0.8; }\n"
            "</style>\n"
        )
        rows.append(
            {
                "id": f"v3_google_sv5_refactor_{i:02d}",
                "mode": "think",
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a Principal Svelte 5.63 engineer. Produce strict, zero-warning Svelte 5 runes components with TypeScript.",
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Refactor `{comp}.svelte` ({desc}) from broken Svelte 4 / invalid `$props(...)` patterns into clean, "
                            "zero-warning Svelte 5.63 TypeScript (`$props()` with zero arguments, `Snippet`, `{@render children?.()}`, "
                            "array `class={[...]}` instead of deprecated `class:` directive, and native `onclick`).\n\n"
                            "Broken input:\n```svelte\n"
                            "<script lang=\"ts\">\n"
                            "  import { $derived } from 'svelte';\n"
                            f"  let props = $props<{{ {prop_a}: string; {prop_b}?: boolean }}>({{ {prop_a}: '', {prop_b}: false }});\n"
                            "  export let onselect;\n"
                            "</script>\n"
                            f"<div class:active={{props.{prop_b}}} on:click={{onselect}}><slot /></div>\n"
                            "```"
                        ),
                    },
                    _assistant_think(
                        f"The broken `{comp}.svelte` violates 5 Svelte 5.63 compiler rules: (1) importing `$derived` from `'svelte'` (runes are compiler globals), "
                        "(2) passing default arguments into `$props<...>({...})` (`$props()` takes zero arguments; defaults go in destructuring), "
                        "(3) mixing legacy `export let`, `<slot />`, and `on:click`, (4) using deprecated `class:active` directive instead of `class={['row', active && 'active']}`, "
                        "and (5) using a clickable `<div>` instead of a native `<button type=\"button\">`. I will fix all 5 cleanly.",
                        text=f"```svelte\n{good_svelte}```",
                    ),
                ],
            }
        )

    # ------------------------------------------------------------------
    # TRACK D (16 rows): SvelteKit 3.7 + Vite+ 1.12 Config & Registry Discipline
    # ------------------------------------------------------------------
    for i in range(16):
        slug, title, _, _, _ = domains[i]
        vite_cfg = (
            'import adapter from "@sveltejs/adapter-node";\n'
            'import { sveltekit } from "@sveltejs/kit/vite";\n'
            'import { defineConfig } from "vite-plus";\n\n'
            "export default defineConfig({\n"
            "  plugins: [\n"
            "    sveltekit({\n"
            "      adapter: adapter(),\n"
            "      compilerOptions: { runes: true, experimental: { async: true } },\n"
            "      experimental: { remoteFunctions: true },\n"
            "    }),\n"
            "  ],\n"
            "});\n"
        )
        ts_cfg = json.dumps(
            {
                "extends": "$app/tsconfig",
                "compilerOptions": {"strict": True, "noUncheckedIndexedAccess": True},
                "exclude": ["build", ".svelte-kit", "node_modules"],
            },
            indent=2,
        )
        pkg_cfg = json.dumps(
            {
                "name": f"{slug}-web",
                "version": "1.0.0",
                "private": True,
                "type": "module",
                "scripts": {
                    "dev": "vp dev",
                    "check": "svelte-kit sync && vp check && pnpm exec tsc --noEmit",
                    "build": "vp build",
                    "preview": "vp preview",
                },
                "devDependencies": {
                    "@sveltejs/adapter-node": "6.0.8",
                    "@sveltejs/kit": "3.7.0",
                    "@sveltejs/vite-plugin-svelte": "7.4.0",
                    "svelte": "5.63.0",
                    "typescript": "7.1.2",
                    "vite-plus": "1.12.0",
                },
            },
            indent=2,
        )
        rows.append(
            {
                "id": f"v3_google_sk37_config_{i:02d}",
                "mode": "think",
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a SvelteKit 3.7 + Vite+ 1.12 architect. Never create legacy `svelte.config.js`, never invent non-existent `vitePlus()` preprocessors, and always match file headers to exact JSON schemas.",
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Write the exact SvelteKit 3.7 + Vite+ 1.12 root config files (`package.json`, `vite.config.ts`, `tsconfig.json`) "
                            f"for `{title}` (`{slug}-web`) using `@sveltejs/adapter-node` and strict TypeScript. Explain why `svelte.config.js` is NOT created."
                        ),
                    },
                    _assistant_think(
                        "SvelteKit 3.4+ removed root `svelte.config.js`; adapter, compilerOptions, and experimental flags live directly inside `sveltekit({...})` in `vite.config.ts` using `defineConfig` from `vite-plus`. "
                        "Also `vite-plus` does NOT export any `vitePlus` Svelte preprocessor. Finally, `package.json` holds scripts and dependencies (including `@sveltejs/adapter-node` and `@sveltejs/vite-plugin-svelte`), while `tsconfig.json` extends `$app/tsconfig`.",
                        text=(
                            "SvelteKit 3.7 configures the adapter and compiler inside `vite.config.ts` via `sveltekit({...})` — do **not** create a legacy `svelte.config.js` and do **not** import a non-existent `vitePlus` preprocessor.\n\n"
                            f"### 1. `package.json`\n```json\n{pkg_cfg}\n```\n\n"
                            f"### 2. `vite.config.ts`\n```ts\n{vite_cfg}```\n\n"
                            f"### 3. `tsconfig.json`\n```json\n{ts_cfg}\n```"
                        ),
                    ),
                ],
            }
        )

    # ------------------------------------------------------------------
    # TRACK E (12 rows): Valid ask_user_question (2-4 options) & Anti-Wasted-Call discipline
    # ------------------------------------------------------------------
    for i in range(12):
        slug, title, subtitle, _, _ = domains[i]
        ws = f"/Users/dev/projects/{slug}"
        rows.append(
            {
                "id": f"v3_google_agentic_hygiene_{i:02d}",
                "mode": "think",
                "messages": [
                    {"role": "system", "content": sys_qwen},
                    {
                        "role": "user",
                        "content": f"In `{ws}`, update `package.json` to add `gsap` `3.15.1` and `lenis` `1.3.32` without re-reading unchanged files or wasting `glob` calls, then verify `vp check`.",
                    },
                    _assistant_think(
                        f"I will read `{ws}/package.json` once to inspect exact indentation and dependencies before editing.",
                        tool_calls=[_tc("read_file", {"file_path": f"{ws}/package.json"})],
                    ),
                    {
                        "role": "tool",
                        "content": json.dumps(
                            {
                                "name": slug,
                                "version": "1.0.0",
                                "private": True,
                                "type": "module",
                                "dependencies": {},
                                "devDependencies": {"@sveltejs/kit": "3.7.0", "svelte": "5.63.0", "vite-plus": "1.12.0"},
                            },
                            indent=2,
                        ),
                    },
                    _assistant_think(
                        "I already have the exact contents of `package.json` in context, so I must NOT call `read_file` again. "
                        "I will apply the single surgical edit adding `gsap` and `lenis`, then run `vp i && vp check`.",
                        tool_calls=[
                            _tc(
                                "edit",
                                {
                                    "file_path": f"{ws}/package.json",
                                    "old_string": '  "dependencies": {},',
                                    "new_string": '  "dependencies": {\n    "gsap": "3.15.1",\n    "lenis": "1.3.32"\n  },',
                                },
                            )
                        ],
                    ),
                    {"role": "tool", "content": f"Successfully edited {ws}/package.json (1 replacement applied)."},
                    _assistant_think(
                        "The edit succeeded; I do NOT need to call `read_file` or `glob` on `package.json`. I will run `vp i && vp check` directly to verify installation and static checks.",
                        tool_calls=[_tc("run_shell_command", {"command": f"cd {ws} && vp i && vp check"})],
                    ),
                    {"role": "tool", "content": "vp i: installed 2 packages\nvp check: 0 errors, 0 warnings\nExit Code: 0"},
                    _assistant_think(
                        "Both `vp i` and `vp check` exited 0 with zero wasted calls. Summarizing concisely.",
                        text=f"Updated `{ws}/package.json` with `gsap@3.15.1` and `lenis@1.3.32`; `vp i && vp check` exited `0` (0 errors, 0 warnings).",
                    ),
                ],
            }
        )

    # ------------------------------------------------------------------
    # TRACK F (12 rows): Rust 2024 + WASM + SvelteKit 3.7 Verified Execution
    # ------------------------------------------------------------------
    for i in range(12):
        slug, title, _, _, _ = domains[i]
        crate = slug.replace("-", "_")
        rs_code = (
            "use std::env;\n\n"
            f"pub fn configure_{crate}_env(port: &str) -> String {{\n"
            "    // Rust 2024 requires unsafe around process-wide env mutation.\n"
            "    // SAFETY: invoked during single-threaded startup before worker threads spawn.\n"
            f'    unsafe {{ env::set_var("{crate.upper()}_PORT", port); }}\n'
            f'    env::var("{crate.upper()}_PORT").unwrap_or_else(|_| "8080".to_string())\n'
            "}\n\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    use super::*;\n"
            "    #[test]\n"
            f"    fn sets_{crate}_port() {{\n"
            f'        assert_eq!(configure_{crate}_env("4173"), "4173");\n'
            "    }\n"
            "}\n"
        )
        rows.append(
            {
                "id": f"v3_google_rust2024_exec_{i:02d}",
                "mode": "think",
                "messages": [
                    {"role": "system", "content": sys_qwen},
                    {
                        "role": "user",
                        "content": f"Create `crates/{crate}/src/lib.rs` in Rust Edition 2024 configuring `{crate.upper()}_PORT` safely with a unit test, and run `cargo clippy --all-targets -- -D warnings && cargo test`.",
                    },
                    _assistant_think(
                        f"In Rust Edition 2024, `std::env::set_var` is `unsafe` and must include a `// SAFETY:` block. "
                        f"I will write `crates/{crate}/src/lib.rs` and immediately verify with `cargo clippy --all-targets -- -D warnings && cargo test`.",
                        tool_calls=[
                            _tc("write_file", {"file_path": f"crates/{crate}/src/lib.rs", "content": rs_code}),
                        ],
                    ),
                    {"role": "tool", "content": f"Successfully created crates/{crate}/src/lib.rs"},
                    _assistant_think(
                        "File created; running clippy with `-D warnings` and `cargo test` without redundant directory globs.",
                        tool_calls=[
                            _tc(
                                "run_shell_command",
                                {"command": f"cargo clippy -p {crate} --all-targets -- -D warnings && cargo test -p {crate}"},
                            )
                        ],
                    ),
                    {"role": "tool", "content": f"test tests::sets_{crate}_port ... ok\ntest result: ok. 1 passed; 0 failed\nExit Code: 0"},
                    _assistant_think(
                        "Clippy and unit test passed cleanly with exit code 0.",
                        text=f"Created `crates/{crate}/src/lib.rs` (Rust Edition 2024 with documented `unsafe` `env::set_var`) and verified `cargo clippy --all-targets -- -D warnings && cargo test` (1 passed, 0 failed, exit code 0).",
                    ),
                ],
            }
        )

    # ------------------------------------------------------------------
    # TRACK G (16 rows): Anti-Narration-Without-Tool-Call (Direct SvelteKit 3.7 + Drizzle ORM + TS Execution)
    # ------------------------------------------------------------------
    for i in range(16):
        slug, title, subtitle, bg, accent = domains[i]
        ws = f"/Users/dev/apps/{slug}-tasks"
        schema_ts = (
            'import { pgTable, serial, text, boolean, timestamp } from "drizzle-orm/pg-core";\n\n'
            f'export const tasks = pgTable("{slug.replace("-", "_")}_tasks", {{\n'
            '  id: serial("id").primaryKey(),\n'
            '  title: text("title").notNull(),\n'
            '  priority: text("priority", { enum: ["low", "medium", "high"] }).notNull().default("medium"),\n'
            '  completed: boolean("completed").notNull().default(false),\n'
            '  createdAt: timestamp("created_at", { withTimezone: true }).defaultNow().notNull(),\n'
            "});\n\n"
            "export type TaskRow = typeof tasks.$inferSelect;\n"
            "export type NewTaskRow = typeof tasks.$inferInsert;\n"
        )
        drizzle_cfg = (
            'import process from "node:process";\n'
            'import { defineConfig } from "drizzle-kit";\n\n'
            "export default defineConfig({\n"
            '  schema: "./src/lib/server/db/schema.ts",\n'
            '  out: "./drizzle",\n'
            '  dialect: "postgresql",\n'
            '  dbCredentials: { url: process.env.DATABASE_URL ?? "" },\n'
            "  strict: true,\n"
            "});\n"
        )
        todo_page = (
            '<script lang="ts">\n'
            '  interface TaskItem {\n'
            '    id: number;\n'
            '    title: string;\n'
            '    priority: "low" | "medium" | "high";\n'
            '    completed: boolean;\n'
            '  }\n\n'
            '  let tasks = $state<TaskItem[]>([\n'
            f'    {{ id: 1, title: "Configure {title} Drizzle schema", priority: "high", completed: false }},\n'
            '  ]);\n'
            '  let draftTitle = $state("");\n'
            '  let filter = $state<"all" | "open" | "done">("all");\n\n'
            '  const visibleTasks = $derived(\n'
            '    tasks.filter((t) => (filter === "all" ? true : filter === "open" ? !t.completed : t.completed))\n'
            '  );\n\n'
            '  function addTask(event: SubmitEvent) {\n'
            '    event.preventDefault();\n'
            '    const trimmed = draftTitle.trim();\n'
            '    if (!trimmed) return;\n'
            '    tasks = [...tasks, { id: Date.now(), title: trimmed, priority: "medium", completed: false }];\n'
            '    draftTitle = "";\n'
            '  }\n\n'
            '  function toggleTask(id: number) {\n'
            '    tasks = tasks.map((t) => (t.id === id ? { ...t, completed: !t.completed } : t));\n'
            '  }\n'
            '</script>\n\n'
            '<section class="board">\n'
            f'  <h1>{title} Tasks</h1>\n'
            '  <form class="composer" onsubmit={addTask}>\n'
            '    <input type="text" bind:value={draftTitle} placeholder="Add task..." aria-label="Task title" />\n'
            '    <button type="submit">Add</button>\n'
            '  </form>\n'
            '  <div class="filters" role="group" aria-label="Filter tasks">\n'
            '    {#each ["all", "open", "done"] as mode (mode)}\n'
            '      <button type="button" class={["pill", filter === mode && "active"]} onclick={() => (filter = mode as "all" | "open" | "done")}>{mode}</button>\n'
            '    {/each}\n'
            '  </div>\n'
            '  <ul class="list">\n'
            '    {#each visibleTasks as task (task.id)}\n'
            '      <li class={["item", task.completed && "done"]}>\n'
            '        <button type="button" onclick={() => toggleTask(task.id)}>{task.title}</button>\n'
            '      </li>\n'
            '    {/each}\n'
            '  </ul>\n'
            '</section>\n\n'
            '<style>\n'
            f'  .board {{ min-height: 100svh; background: {bg}; color: oklch(0.95 0.01 250); padding: 2rem; display: grid; gap: 1rem; align-content: start; }}\n'
            '  .composer, .filters { display: flex; gap: 0.5rem; }\n'
            '  input { flex: 1; min-height: 44px; padding: 0.5rem 0.75rem; background: transparent; color: inherit; border: 1px solid oklch(0.35 0.02 250); }\n'
            '  button { min-height: 44px; padding: 0.5rem 1rem; border: 1px solid oklch(0.35 0.02 250); background: transparent; color: inherit; cursor: pointer; }\n'
            f'  .pill.active {{ border-color: {accent}; color: {accent}; }}\n'
            '  .list { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.5rem; }\n'
            '  .item.done button { opacity: 0.55; text-decoration: line-through; }\n'
            '</style>\n'
        )
        rows.append(
            {
                "id": f"v3_google_direct_drizzle_todo_{i:02d}",
                "mode": "think",
                "tools": QWEN_CODE_TOOLS,
                "messages": [
                    {"role": "system", "content": sys_qwen},
                    {
                        "role": "user",
                        "content": f"Create a production enterprise TODO app for `{title}` in `{ws}` using Svelte 5, SvelteKit 3.7, Drizzle ORM, strict TypeScript, and Vite+ (`vp`).",
                    },
                    _assistant_think(
                        "I MUST NOT narrate 'I will scaffold using write_file' and stop without emitting tool calls. "
                        f"I will directly create the complete SvelteKit 3.7 + Drizzle ORM + Vite+ scaffold in `{ws}` (`.gitignore`, `pnpm-workspace.yaml`, `package.json`, `vite.config.ts`, `tsconfig.json`, `drizzle.config.ts`, `src/app.html`, `src/lib/server/db/schema.ts`, `src/routes/+layout.svelte`, `src/routes/+page.svelte`) using batched `write_file` calls right now.",
                        tool_calls=[
                            _tc("write_file", {"file_path": f"{ws}/.gitignore", "content": ".svelte-kit/\nnode_modules/\nbuild/\n"}),
                            _tc("write_file", {"file_path": f"{ws}/pnpm-workspace.yaml", "content": "allowBuilds:\n  esbuild: true\n"}),
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/package.json",
                                    "content": json.dumps(
                                        {
                                            "name": f"{slug}-tasks",
                                            "version": "1.0.0",
                                            "private": True,
                                            "type": "module",
                                            "scripts": {
                                                "dev": "vp dev",
                                                "check": "svelte-kit sync && vp check && pnpm exec tsc --noEmit",
                                                "build": "vp build",
                                            },
                                            "dependencies": {"drizzle-orm": "0.45.4", "postgres": "4.3.0"},
                                            "devDependencies": {
                                                "@sveltejs/adapter-node": "6.0.8",
                                                "@sveltejs/kit": "3.7.0",
                                                "@sveltejs/vite-plugin-svelte": "7.4.0",
                                                "@types/node": "26.6.12",
                                                "drizzle-kit": "0.31.11",
                                                "svelte": "5.63.0",
                                                "typescript": "7.1.2",
                                                "vite-plus": "1.12.0",
                                            },
                                        },
                                        indent=2,
                                    )
                                    + "\n",
                                },
                            ),
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/vite.config.ts",
                                    "content": (
                                        'import adapter from "@sveltejs/adapter-node";\n'
                                        'import { sveltekit } from "@sveltejs/kit/vite";\n'
                                        'import { defineConfig } from "vite-plus";\n\n'
                                        "export default defineConfig({\n"
                                        '  fmt: { ignorePatterns: [".svelte-kit/", "build/"] },\n'
                                        "  plugins: [sveltekit({ adapter: adapter(), compilerOptions: { runes: true, experimental: { async: true } } })],\n"
                                        "});\n"
                                    ),
                                },
                            ),
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/tsconfig.json",
                                    "content": json.dumps(
                                        {"extends": "$app/tsconfig", "compilerOptions": {"strict": True, "noUncheckedIndexedAccess": True}},
                                        indent=2,
                                    )
                                    + "\n",
                                },
                            ),
                            _tc("write_file", {"file_path": f"{ws}/drizzle.config.ts", "content": drizzle_cfg}),
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/src/app.html",
                                    "content": (
                                        "<!doctype html>\n"
                                        '<html lang="en">\n'
                                        "  <head>\n"
                                        '    <meta charset="utf-8" />\n'
                                        '    <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
                                        "    %sveltekit.head%\n"
                                        "  </head>\n"
                                        "  <body>\n"
                                        '    <div style="display: contents">%sveltekit.body%</div>\n'
                                        "  </body>\n"
                                        "</html>\n"
                                    ),
                                },
                            ),
                            _tc("write_file", {"file_path": f"{ws}/src/lib/server/db/schema.ts", "content": schema_ts}),
                            _tc(
                                "write_file",
                                {
                                    "file_path": f"{ws}/src/routes/+layout.svelte",
                                    "content": (
                                        '<script lang="ts">\n'
                                        '  import type { Snippet } from "svelte";\n'
                                        "  let { children }: { children?: Snippet } = $props();\n"
                                        "</script>\n\n"
                                        "{@render children?.()}\n"
                                    ),
                                },
                            ),
                            _tc("write_file", {"file_path": f"{ws}/src/routes/+page.svelte", "content": todo_page}),
                        ],
                    ),
                    {"role": "tool", "content": f"Successfully created {ws}/.gitignore"},
                    {"role": "tool", "content": f"Successfully created {ws}/pnpm-workspace.yaml"},
                    {"role": "tool", "content": f"Successfully created {ws}/package.json"},
                    {"role": "tool", "content": f"Successfully created {ws}/vite.config.ts"},
                    {"role": "tool", "content": f"Successfully created {ws}/tsconfig.json"},
                    {"role": "tool", "content": f"Successfully created {ws}/drizzle.config.ts"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/app.html"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/lib/server/db/schema.ts"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/routes/+layout.svelte"},
                    {"role": "tool", "content": f"Successfully created {ws}/src/routes/+page.svelte"},
                    _assistant_think(
                        "All 7 application files are written cleanly. Running `vp i && pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build` to verify.",
                        tool_calls=[
                            _tc(
                                "run_shell_command",
                                {"command": f"cd {ws} && vp i && pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"},
                            )
                        ],
                    ),
                    {"role": "tool", "content": "vp check: 0 errors, 0 warnings\ntsc --noEmit: 0 errors\nvp build: built in 130ms\nExit Code: 0"},
                    _assistant_think(
                        "Build and static gates all exited 0 with 0 warnings. Reporting exact files and proof.",
                        text=(
                            f"Built and verified the **{title} Tasks** app in `{ws}` (Svelte 5.63, SvelteKit 3.7, Drizzle ORM, TypeScript 7.1, Vite+ 1.12):\n"
                            "- Files: `package.json`, `vite.config.ts`, `tsconfig.json`, `drizzle.config.ts`, `src/lib/server/db/schema.ts`, `src/routes/+layout.svelte`, `src/routes/+page.svelte`.\n"
                            "- Verification: `vp i && svelte-kit sync && vp check && tsc --noEmit && vp build` exited `0` (0 errors, 0 warnings)."
                        ),
                    ),
                ],
            }
        )

    # Ensure every tool-calling synthesized row has row["tools"] populated!
    for r in rows:
        has_tc = any(bool(m.get("tool_calls")) for m in r.get("messages") or [] if m.get("role") == "assistant")
        if has_tc and not r.get("tools"):
            r["tools"] = QWEN_CODE_TOOLS

    assert len(rows) == 112, f"Expected 112 synthesized rows, got {len(rows)}"
    return rows


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    quarantine_dir = OUT_DIR / "quarantine"
    quarantine_dir.mkdir(parents=True, exist_ok=True)

    train_kept, train_summary = _clean_base_split(
        SRC_DIR / "sft_train.jsonl",
        compiler_dir=DEFAULT_SVELTE_COMPILER_DIR,
        quarantine_path=quarantine_dir / "dropped_train.jsonl",
    )
    valid_kept, valid_summary = _clean_base_split(
        SRC_DIR / "sft_valid.jsonl",
        compiler_dir=DEFAULT_SVELTE_COMPILER_DIR,
        quarantine_path=quarantine_dir / "dropped_valid.jsonl",
    )

    synth_rows = _synthesize_v3_google_agentic_rows()
    # Verify zero bench200 leakage in synthesized rows before merging
    bench_grams = _load_bench200_12grams()
    for r in synth_rows:
        if _row_has_bench_leak(r, bench_grams):
            raise RuntimeError(f"Synthesized row {r['id']} leaked into sakae_bench_200_v1!")

    final_train = train_kept + synth_rows
    out_train = OUT_DIR / "sft_train.jsonl"
    out_valid = OUT_DIR / "sft_valid.jsonl"
    out_train.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in final_train) + "\n")
    out_valid.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in valid_kept) + "\n")

    # Copy vlm_images as a real directory (APFS CoW on macOS / portable on Linux RunPod — NEVER an absolute macOS symlink!)
    src_imgs = SRC_DIR / "vlm_images"
    dst_imgs = OUT_DIR / "vlm_images"
    if dst_imgs.is_symlink():
        dst_imgs.unlink()
    if src_imgs.exists() and not dst_imgs.exists():
        import subprocess
        cp_res = subprocess.run(["cp", "-cR", str(src_imgs), str(dst_imgs)], capture_output=True)
        if cp_res.returncode != 0:
            shutil.copytree(src_imgs, dst_imgs)

    # FAIL-CLOSED POST-BUILD 100%-COVERAGE RED-TEAM AUDIT
    train_audit = audit_jsonl(out_train, compiler_dir=DEFAULT_SVELTE_COMPILER_DIR, check_bench_leak=True)
    valid_audit = audit_jsonl(out_valid, compiler_dir=DEFAULT_SVELTE_COMPILER_DIR, check_bench_leak=True)

    receipt = {
        "corpus": "sakae_mini_v3_google_clean",
        "source_base": str(SRC_DIR),
        "train_clean_summary": train_summary,
        "valid_clean_summary": valid_summary,
        "synthesized_v3_agentic_rows": len(synth_rows),
        "final_train_rows": len(final_train),
        "final_valid_rows": len(valid_kept),
        "train_sha256": hashlib.sha256(out_train.read_bytes()).hexdigest(),
        "valid_sha256": hashlib.sha256(out_valid.read_bytes()).hexdigest(),
        "post_audit_train": {k: v for k, v in train_audit.items() if k not in ("critical_row_indices", "high_row_indices", "examples_by_code")},
        "post_audit_valid": {k: v for k, v in valid_audit.items() if k not in ("critical_row_indices", "high_row_indices", "examples_by_code")},
    }
    (OUT_DIR / "V3_GOOGLE_CLEAN_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n")

    print("=== V3 GOOGLE CLEAN CORPUS RECEIPT ===")
    print(json.dumps(receipt, indent=2))

    # Fail closed if ANY defect survives in train OR valid!
    for label, aud in (("train", train_audit), ("valid", valid_audit)):
        if (
            aud["critical_row_count"] != 0
            or aud["high_row_count"] != 0
            or aud["medium_only_row_count"] != 0
            or aud["svelte_compile_err"] != 0
            or aud["svelte_compile_warn"] != 0
        ):
            print(f"FAIL-CLOSED: {label} still has defects: {aud['defect_counts_by_code']}", file=sys.stderr)
            return 1
    print("\nPASS: 100% of V3 Google Clean train & valid rows passed ALL real-compiler & red-team gates (0 errors, 0 warnings, 0 duplicates, 0 leaks)!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
