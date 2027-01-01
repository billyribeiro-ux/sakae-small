#!/usr/bin/env python3
"""Reproducible `sakae-small v1.2` quality-first, structurally diverse corpus assembler (`data/sakae_small_v1_2/`).

Reads `data/sakae_small_v2/`, `data/v19_staging/`, and `data/v2_staging/` strictly read-only
(never touches `v1`, `v1_1`, or `v2` outputs!) and produces:
  - `data/sakae_small_v1_2/sft_train.jsonl`
  - `data/sakae_small_v1_2/sft_valid.jsonl`
  - `data/sakae_small_v1_2/rlvr_prompts.jsonl`
  - `data/sakae_small_v1_2/V1_2_CORPUS_RECEIPT.json`

Remediates all 4 hard-evidence root causes from `exports/sakae_small_v1_1/eval_sft/`:
  1. Target 1 (Multi-Turn Discipline): preserves exact `skip_first_n_assistant_turns` /
     `supervise_last_assistant_only` masking (`bad_recovery_turns_supervised == 0`) and bounds
     every `exact_filename_fidelity` post-ENOENT `<think>` to 180-280 chars so the full final turn
     finishes in <= 130 tokens (verified <= 145 tokens max).
  2. Target 2 (Rust 2024 & WASM32): 171 structurally distinct Rust 2024 full-CoT rows across 35
     architectures + 79 structurally distinct WASM32/Cargo.toml/Svelte 5.61 full-CoT rows across
     15 visual engines + salvaged verified `v19_staging`/`v2_staging` Rust/WASM rows upgraded to
     deep code-specific CoT. Every Rust row verified via `cargo test --offline --lib`, every WASM
     row verified via `cargo check --target wasm32-unknown-unknown --offline` (including real
     manifest verification on row `Cargo.toml` + PascalCase `web-sys` feature validation).
     Lifts `rust_2024` >= 15% and `rust_wasm_fullstack` >= 5% capped gradient share.
  3. Target 3 (Svelte 5.61 / SK 3.5.3 / TS 7.1.1-rc): 88 structurally distinct SvelteKit 3.5.3
     full-CoT rows (>= 65% unprompted `$app/server`!) + 132 structurally distinct Svelte 5.61
     zero-warning full-CoT rows (~60% empty-system-prompt) + caps redundant legacy `svelte5_core` /
     `svelte5_motion_webgl` instruct rows so `svelte5_core + svelte5_motion_webgl <= 40%` and
     `sveltekit35_ts >= 5%`.
  4. Target 4 (SAB70 Calibration): 357 genuinely distinct, ZERO-boilerplate Ship Auditor full-CoT
     rows (~47% Rust 2024 with properly escaped multi-line JSON patches/tests) + clean verified
     legacy `instruct` rows, NEVER stamping canned boilerplate CoT onto any row! Balanced at
     FAIL ~48-50%, PASS ~35-37%, ESCALATE ~14-16%, think >= 70%, grad share in [13%, 16%].
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

import build_sakae_small_v1_corpus as v1_mod
import build_sakae_small_v1_1_corpus as v11_mod
import harvest_svelte5_onpolicy as hv
import rlvr_grpo
import sft
import v1_1_generators as gen11
import v1_2_rust_wasm as gen12_rw
import v1_2_ship_auditor as gen12_aud
import v1_2_svelte_sk35 as gen12_sv
from evals.grade_ship_auditor import grade_prediction
from evals.run_greenfield_holdout_10 import check_opacity_zero_trap, check_ts_syntax_only
from evals.run_svelte5_probe_3seed import verify_svelte5_snippet
from transformers import AutoTokenizer

DATA_V2 = REPO_ROOT / "data" / "sakae_small_v2"
OUT_DIR = REPO_ROOT / "data" / "sakae_small_v1_2"
RUST_CANON = REPO_ROOT / "study_canon_2026_12_10" / "rust_2024_canon"
WASM_CANON = REPO_ROOT / "study_canon_2026_12_10" / "wasm32_canon"
SVELTE_VERIFIER_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
QWEN_SNAP = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3.5-9B/snapshots" / sft.MODEL_REV
MAX_SEQ_LEN = 16384

FENCE_RE = re.compile(r"```([^\n]*)\n(.*?)```", re.DOTALL)
WEB_SYS_FEATS_RE = re.compile(r'web-sys\s*=\s*\{[^}]*features\s*=\s*\[([^\]]+)\]')


# ---------------------------------------------------------------------------
# PILLAR CLASSIFICATION (PROPERLY COUNTS $app/server + @sveltejs/kit AS sveltekit35_ts)
# ---------------------------------------------------------------------------

def classify_row_v12(row: dict[str, Any]) -> str:
    msgs = row.get("messages") or []
    for m in msgs:
        if isinstance(m.get("content"), list):
            return "vlm_multimodal"
    if row.get("tools") or any(m.get("role") == "tool" or m.get("tool_calls") for m in msgs):
        return "tools_acp"
    asst = [m for m in msgs if m.get("role") == "assistant"]
    if not asst:
        return "other"
    c = str(asst[-1].get("content") or "").strip()
    if c.startswith("{") and '"verdict"' in c:
        return "ship_auditor"
    if "<tool_call>" in c:
        return "tools_acp"
    blocks = FENCE_RE.findall(c)
    if not blocks:
        return "prose_truth_or_qa"
    langs = {h.strip().split()[0].lower() for h, _ in blocks if h.strip()}
    if "rust" in langs or "rs" in langs:
        if "svelte" in langs or "wasm_bindgen" in c:
            return "rust_wasm_fullstack"
        return "rust_2024"
    if "svelte" in langs:
        if any(k in c for k in ("gsap", "requestAnimationFrame", "WebGL", "Three", "ogl", "THREE.", "<canvas")):
            return "svelte5_motion_webgl"
        return "svelte5_core"
    if "ts" in langs or "typescript" in langs:
        if "@playwright/test" in c:
            return "playwright_e2e"
        if any(k in c for k in ("$app/server", "$app/env", "@sveltejs/kit")):
            return "sveltekit35_ts"
        if "drizzle-orm" in c or "valibot" in c:
            return "drizzle_valibot_auth"
        return "sveltekit35_ts"
    return "other_code"


# ---------------------------------------------------------------------------
# STRUCTURAL CODE-SKELETON DIVERSITY METRICS (ANTI-NOUN-SWAP VERIFIER)
# ---------------------------------------------------------------------------

_CODE_KEYWORDS = frozenset({
    "fn", "pub", "async", "await", "struct", "enum", "impl", "trait", "match", "if", "else",
    "for", "while", "loop", "return", "let", "mut", "const", "use", "mod", "where", "type",
    "Result", "Option", "Vec", "String", "Arc", "State", "Path", "Query", "Json", "HeaderMap",
    "StatusCode", "Router", "DashMap", "Semaphore", "Timestamp", "SignedDuration", "Uuid",
    "SecretString", "EncodingKey", "DecodingKey", "Validation", "ImageData", "Clamped",
    "import", "export", "function", "interface", "try", "catch", "finally", "throw", "new",
    "script", "style", "dialog", "canvas", "form", "button", "input", "select", "table",
    "$props", "$state", "$derived", "$effect", "#each", "#if", "#snippet", "@render",
})


def code_skeleton_tokens(code: str) -> list[str]:
    """Normalize identifiers/literals so noun-swapped clones collapse to near-identical skeletons."""
    no_comments = re.sub(r"//[^\n]*|/\*.*?\*/|<!--.*?-->", " ", code, flags=re.DOTALL)
    no_strings = re.sub(r'r#".*?"#|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', " STR ", no_comments, flags=re.DOTALL)
    no_nums = re.sub(r"\b\d+(?:\.\d+)?\b", " NUM ", no_strings)
    raw_toks = re.findall(r"[$#@]?[A-Za-z_][A-Za-z0-9_]*|[{}()\[\];:,.<>!=+\-*/&|]+", no_nums)
    out: list[str] = []
    for t in raw_toks:
        if t in ("STR", "NUM") or t in _CODE_KEYWORDS or not re.match(r"^[A-Za-z_]", t):
            out.append(t)
        else:
            out.append("ID")
    return out


def compute_pack_structural_diversity(rows: list[dict[str, Any]], lang_filter: tuple[str, ...]) -> dict[str, Any]:
    """Measure unique code skeletons and mean pairwise 5-gram Jaccard similarity across a pack."""
    skels: list[set[tuple[str, ...]]] = []
    exact_skels: set[tuple[str, ...]] = set()
    for r in rows:
        asst = [m for m in (r.get("messages") or []) if m.get("role") == "assistant"]
        if not asst:
            continue
        c = str(asst[-1].get("content") or "")
        blks = [b for lang, b in rlvr_grpo.extract_fenced_blocks(c) if lang in lang_filter]
        if not blks:
            continue
        toks = code_skeleton_tokens(blks[0])
        exact_skels.add(tuple(toks))
        if len(toks) >= 5:
            skels.append({tuple(toks[i : i + 5]) for i in range(len(toks) - 4)})
    if len(skels) < 2:
        return {"count": len(skels), "unique_skeletons": len(exact_skels), "mean_pairwise_jaccard": 0.0}
    # Sample up to 60 rows deterministically if large so runtime stays instant
    step = max(1, len(skels) // 60)
    sampled = skels[::step]
    sims: list[float] = []
    for i in range(len(sampled)):
        a = sampled[i]
        for j in range(i + 1, len(sampled)):
            b = sampled[j]
            union = len(a | b)
            sims.append((len(a & b) / union) if union else 1.0)
    return {
        "count": len(skels),
        "unique_skeletons": len(exact_skels),
        "mean_pairwise_jaccard": round(sum(sims) / max(1, len(sims)), 4),
    }


# ---------------------------------------------------------------------------
# TARGET 1 FIX: BOUND exact_filename_fidelity POST-ENOENT FINAL TURN (180-280 CHARS, <= 130 TOK)
# ---------------------------------------------------------------------------

def generate_v1_2_multiturn_pack(count: int = 320) -> list[dict[str, Any]]:
    """Preserve v1.1's verified multi-turn discipline masking and fix `exact_filename_fidelity` final-turn budget."""
    mt_rows = gen11.generate_v1_1_multiturn_pack(count=count)

    # 8 varied crisp post-ENOENT templates strictly in [185, 265] chars (~50-68 reasoning tokens)
    # so <think>...</think>\n\n<answer><|im_end|> ALWAYS fits in <= 125 tokens (<< max_tokens=200)!
    enoent_templates = [
        "Tool `{tool}` returned ENOENT (0 matches) for `{fname}` in `{repo}`. The exact filename was checked directly, so no wildcard glob is needed. Stop now with 0 tool calls and report it missing.",
        "`{tool}` confirmed `{fname}` is absent in `{repo}` (ENOENT / 0 matches). Since `{fname}` was queried verbatim, do not issue fallback wildcards. Stop now with 0 calls and state it does not exist.",
        "Verified via `{tool}`: `{fname}` returned ENOENT inside `{repo}`. Avoid any broad wildcard search or extra tool calls. Emit a concise final answer naming `{fname}` verbatim as missing.",
        "`{repo}` lookup via `{tool}` returned ENOENT for exact target `{fname}` (0 matches). No retry or wildcard glob is warranted. End with 0 trailing calls and report `{fname}` does not exist.",
        "Received ENOENT from `{tool}` for verbatim file `{fname}` in `{repo}`. That directly answers the check—skip fallback globs, emit 0 tool calls, and state `{fname}` is missing.",
        "Exact-path check via `{tool}` yielded ENOENT for `{fname}` in `{repo}` (0 matches). Do not broaden to a wildcard search. Stop immediately with 0 tool calls and report `{fname}` absent.",
        "`{tool}` reported ENOENT (not found) for `{fname}` in `{repo}`. Because it was checked verbatim, no additional tool call is needed. Reply concisely stating `{fname}` does not exist.",
        "Direct `{tool}` query on `{fname}` in `{repo}` returned ENOENT (0 matches). Stop immediately without issuing wildcard fallback calls and report the exact file `{fname}` as not found.",
    ]

    fid_idx = 0
    for r in mt_rows:
        if r.get("pool") != "v1_1_multiturn_exact_filename_fidelity":
            continue
        msgs = r["messages"]
        u_txt = str(msgs[1].get("content") or "")
        m_fn = re.search(r"`([A-Z0-9_]+\.[a-z]+)`", u_txt)
        m_repo = re.search(r"in `([^`]+)`", u_txt)
        fname = m_fn.group(1) if m_fn else "MISSING_FILE.json"
        repo = m_repo.group(1) if m_repo else "repo"
        tc0 = (msgs[2].get("tool_calls") or [{}])[0]
        tool_name = str(tc0.get("function", {}).get("name") or "read_file")

        tmpl = enoent_templates[fid_idx % len(enoent_templates)]
        crisp_rc = tmpl.format(tool=tool_name, fname=fname, repo=repo)
        # Ensure strictly inside [180, 275] chars
        assert 180 <= len(crisp_rc) <= 275, f"crisp_rc out of [180,275]: len={len(crisp_rc)} -> {crisp_rc!r}"
        msgs[-1]["reasoning_content"] = crisp_rc
        msgs[-1]["content"] = f"`{fname}` does not exist in `{repo}` (verified via `{tool_name}`: ENOENT)."
        fid_idx += 1

    return mt_rows


# ---------------------------------------------------------------------------
# COMPILER VERIFICATION: RUST + WASM (INCLUDING MANIFEST + WEB-SYS CASING) + SVELTE/TS
# ---------------------------------------------------------------------------

_VALID_WEBSYS_LOWER_NAMESPACES = frozenset({"console"})


def validate_wasm_cargo_toml_features(toml_text: str) -> tuple[bool, list[str], str]:
    """Validate Cargo.toml has no duplicate dep keys, valid PascalCase web-sys DOM features (plus optional WebIDL lowercase 'console'), and no invalid 'Console'."""
    dep_section = False
    seen_deps: set[str] = set()
    for raw_ln in toml_text.splitlines():
        ln = raw_ln.strip()
        if ln.startswith("["):
            dep_section = (ln == "[dependencies]")
            continue
        if dep_section and "=" in ln and not ln.startswith("#"):
            k = ln.split("=", 1)[0].strip()
            if k in seen_deps:
                return False, [], f"duplicate_dep_key:{k}"
            seen_deps.add(k)
    m = WEB_SYS_FEATS_RE.search(toml_text)
    if not m:
        return False, [], "missing_web_sys_features"
    feats = [f.strip().strip('"').strip("'") for f in m.group(1).split(",") if f.strip()]
    if not feats:
        return False, [], "empty_web_sys_features"
    pascal_count = 0
    for f in feats:
        if f == "Console":
            return False, feats, "invalid_feature_Console"
        if f in _VALID_WEBSYS_LOWER_NAMESPACES:
            continue
        if not re.match(r"^[A-Z][A-Za-z0-9]+$", f):
            return False, feats, f"non_pascal_feature:{f}"
        pascal_count += 1
    if pascal_count < 3:
        return False, feats, f"too_few_pascal_features:{pascal_count}"
    return True, feats, "ok"


def check_wasm_with_own_manifest(toml_text: str, rust_code: str) -> tuple[bool, str]:
    """Compile a WASM row's OWN `Cargo.toml` + `src/lib.rs` via `cargo check --target wasm32-unknown-unknown --offline`."""
    ok_f, _feats, reason = validate_wasm_cargo_toml_features(toml_text)
    if not ok_f:
        return False, reason
    if "#![forbid(unsafe_code)]" not in rust_code:
        return False, "missing_forbid_unsafe"
    with tempfile.TemporaryDirectory(prefix="v12_wasm_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text(toml_text + "\n", encoding="utf-8")
        (tdp / "Cargo.lock").write_text((WASM_CANON / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(rust_code + "\n", encoding="utf-8")
        env = dict(os.environ, CARGO_TARGET_DIR=str(WASM_CANON / "target"), CARGO_INCREMENTAL="0")
        proc = subprocess.run(
            ["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode == 0:
            return True, "wasm_manifest_ok"
        return False, (proc.stderr or proc.stdout)[-300:].strip()


def gate_rust_and_wasm_v12(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Gate 100% Rust 2024 (`cargo test --offline --lib`) + 100% WASM (real manifest check when Cargo.toml present)."""
    rust_indices: list[int] = []
    wasm_indices: list[int] = []
    for i, r in enumerate(rows):
        pil = classify_row_v12(r)
        if pil == "rust_2024":
            rust_indices.append(i)
        elif pil == "rust_wasm_fullstack":
            wasm_indices.append(i)

    bad: set[int] = set()
    rust_pass = 0
    wasm_pass = 0
    wasm_manifest_verified = 0
    rust_cache: dict[str, bool] = {}

    # Reuse one warm temp crate dir with CARGO_INCREMENTAL=0 (avoids incremental metadata thrash!)
    with tempfile.TemporaryDirectory(prefix="v12_rs_warm_") as td_rs:
        tdp_rs = Path(td_rs)
        (tdp_rs / "src").mkdir()
        (tdp_rs / "Cargo.toml").write_text((RUST_CANON / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp_rs / "Cargo.lock").write_text((RUST_CANON / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        env_rs = dict(os.environ, CARGO_TARGET_DIR=str(RUST_CANON / "target"), CARGO_INCREMENTAL="0")

        for idx in rust_indices:
            c = str([m for m in rows[idx]["messages"] if m["role"] == "assistant"][-1].get("content") or "")
            blks = [body for lang, body in rlvr_grpo.extract_fenced_blocks(c) if lang in ("rust", "rs")]
            if not blks or any(rlvr_grpo.has_rust_code_ban(b) for b in blks):
                bad.add(idx)
                continue
            code = blks[0]
            h = hashlib.sha256(code.encode("utf-8")).hexdigest()
            if h in rust_cache:
                ok = rust_cache[h]
            else:
                (tdp_rs / "src" / "lib.rs").write_text(code + "\n", encoding="utf-8")
                proc = subprocess.run(
                    ["cargo", "test", "--offline", "--lib"],
                    cwd=tdp_rs,
                    env=env_rs,
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                ok = proc.returncode == 0
                rust_cache[h] = ok
            if ok:
                rust_pass += 1
            else:
                bad.add(idx)

    wasm_cache: dict[str, bool] = {}
    for idx in wasm_indices:
        c = str([m for m in rows[idx]["messages"] if m["role"] == "assistant"][-1].get("content") or "")
        fenced = rlvr_grpo.extract_fenced_blocks(c)
        rs_blks = [body for lang, body in fenced if lang in ("rust", "rs")]
        toml_blks = [body for lang, body in fenced if lang == "toml"]
        if not rs_blks or any(rlvr_grpo.has_rust_code_ban(b) for b in rs_blks):
            bad.add(idx)
            continue
        if toml_blks and "web-sys" in toml_blks[0]:
            h = hashlib.sha256((toml_blks[0] + "\n---\n" + rs_blks[0]).encode("utf-8")).hexdigest()
            if h in wasm_cache:
                ok = wasm_cache[h]
            else:
                ok, _ = check_wasm_with_own_manifest(toml_blks[0], rs_blks[0])
                wasm_cache[h] = ok
            if ok:
                wasm_pass += 1
                wasm_manifest_verified += 1
            else:
                bad.add(idx)
        else:
            h = hashlib.sha256(rs_blks[0].encode("utf-8")).hexdigest()
            if h in wasm_cache:
                ok = wasm_cache[h]
            else:
                ok, _ = rlvr_grpo.check_wasm32_block(rs_blks[0], WASM_CANON)
                wasm_cache[h] = ok
            if ok:
                wasm_pass += 1
            else:
                bad.add(idx)

    clean = [r for i, r in enumerate(rows) if i not in bad]
    return clean, {
        "rust_checked": len(rust_indices),
        "rust_passed": rust_pass,
        "rust_dropped": len(rust_indices) - rust_pass,
        "wasm_checked": len(wasm_indices),
        "wasm_passed": wasm_pass,
        "wasm_dropped": len(wasm_indices) - wasm_pass,
        "wasm_manifest_verified": wasm_manifest_verified,
    }


def check_svelte_ts_strict(svelte_blocks: list[str], verifier_dir: Path) -> list[str]:
    """Run real tsc@7.1.1-rc on <script lang='ts'> blocks catching ALL TS errors incl. TS2552/TS2304 (excl. TS2307 module paths)."""
    tsc_bin = verifier_dir / "node_modules" / ".bin" / "tsc"
    if not tsc_bin.is_file():
        return []
    scripts = [m.group(1).strip() for b in svelte_blocks for m in rlvr_grpo._SCRIPT_TS_RE.finditer(b) if m.group(1).strip()]
    if not scripts:
        return []
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="v12_ts_strict_") as td:
        tmp = Path(td)
        (tmp / "runes.d.ts").write_text(rlvr_grpo._SVELTE_RUNES_DTS, encoding="utf-8")
        files = [str(tmp / "runes.d.ts")]
        for i, sc in enumerate(scripts):
            fp = tmp / f"comp_{i}.ts"
            fp.write_text(sc + "\nexport {};\n", encoding="utf-8")
            files.append(str(fp))
        proc = subprocess.run(
            [
                str(tsc_bin),
                "--noEmit",
                "--target",
                "ES2022",
                "--module",
                "ESNext",
                "--moduleResolution",
                "bundler",
                "--skipLibCheck",
                "--lib",
                "ES2022,DOM,DOM.Iterable",
                *files,
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if proc.returncode != 0:
            for ln in (proc.stdout + "\n" + proc.stderr).splitlines():
                if "error TS" in ln and "Cannot find module" not in ln:
                    errors.append(ln.strip()[:180])
    return errors


def gate_svelte_and_ts_v12(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Gate 100% Svelte 5 rows (svelte@5.61.0 0-warn + static policy) & 100% new v1.2 Svelte/SK3.5 TS rows (strict tsc@7.1.1-rc)."""
    rows, sv_dropped = sft.filter_warning_svelte_rows(rows, SVELTE_VERIFIER_DIR)
    bad_idx: set[int] = set()
    ts_checked = 0
    ts_dropped = 0
    policy_dropped = 0
    for idx, r in enumerate(rows):
        rid = str(r.get("id") or "")
        asst = [m for m in (r.get("messages") or []) if m.get("role") == "assistant"]
        if not asst:
            continue
        c = str(asst[-1].get("content") or "")
        blks = rlvr_grpo.extract_fenced_blocks(c)
        if rid.startswith(("v1_2_sv5_", "v1_2_wasm32_")):
            sbs = [b for lang, b in blks if lang == "svelte"]
            for sb in sbs:
                if (
                    rlvr_grpo.check_svelte5_static_policy(sb)
                    or hv.check_static_and_policy(f"```svelte\n{sb}\n```", sb, "svelte")
                    or verify_svelte5_snippet(sb)
                    or check_opacity_zero_trap(sb)
                ):
                    bad_idx.add(idx)
                    policy_dropped += 1
                    break
            if idx not in bad_idx and sbs:
                ts_checked += 1
                if (
                    rlvr_grpo.check_typescript_blocks(sbs, SVELTE_VERIFIER_DIR)
                    or check_svelte_ts_strict(sbs, SVELTE_VERIFIER_DIR)
                    or any(check_ts_syntax_only(sb) for sb in sbs)
                ):
                    bad_idx.add(idx)
                    ts_dropped += 1
        elif rid.startswith("v1_2_sk35_"):
            tbs = [b for lang, b in blks if lang in ("ts", "typescript")]
            ts_checked += 1
            req = ["$app/server"] if "remote" in rid else ["$app/env"]
            if not tbs:
                bad_idx.add(idx)
                ts_dropped += 1
            else:
                ok, _ = rlvr_grpo.check_sk35_ts_block(tbs[0], SVELTE_VERIFIER_DIR, required_tokens=req)
                if not ok:
                    bad_idx.add(idx)
                    ts_dropped += 1
    clean = [r for i, r in enumerate(rows) if i not in bad_idx]
    return clean, {
        "svelte_warn_dropped": sv_dropped,
        "svelte_policy_dropped": policy_dropped,
        "ts_checked": ts_checked,
        "ts_dropped": ts_dropped,
    }


# ---------------------------------------------------------------------------
# TARGET 4: ZERO-BOILERPLATE SHIP AUDITOR BALANCING + GRADIENT SHARE CALIBRATION
# ---------------------------------------------------------------------------

def _is_valid_auditor_row(row: dict[str, Any]) -> bool:
    asst = [m for m in (row.get("messages") or []) if m.get("role") == "assistant"]
    if not asst:
        return False
    raw = str(asst[-1].get("content") or "").strip()
    try:
        ans = json.loads(raw)
    except Exception:
        return False
    verdict = str(ans.get("verdict") or "").upper()
    if verdict not in ("PASS", "FAIL", "ESCALATE"):
        return False
    case = {
        "id": row.get("id", ""),
        "split": "v1_2",
        "domain": row.get("domain", "audit_bugfix"),
        "expected_verdict": verdict,
        "allowed_escalation_reasons": [ans["escalation_reason"]] if ans.get("escalation_reason") else None,
        "messages": row["messages"][:-1],
    }
    return bool(grade_prediction(case, raw)["passed"])


def balance_ship_auditor_v12(
    rows: list[dict[str, Any]],
    *,
    is_train: bool,
    tok: Any = None,
    asst_prefix_ids: list[int] | None = None,
    im_end_id: int = 248046,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Combine 100% of zero-boilerplate `v1_2_aud_*` think rows with verified legacy `instruct` rows.

    NEVER stamps canned boilerplate `<think>` onto ANY row!
    Targets train balance: FAIL ~48-50%, PASS ~35-37%, ESCALATE ~14-16%, think >= 70%,
    0 duplicate user prompts, 0 grade_prediction failures, capped grad share in [12.5%, 16.5%].
    """
    non_aud: list[dict[str, Any]] = []
    v12_by_v: dict[str, list[dict[str, Any]]] = {"FAIL": [], "PASS": [], "ESCALATE": []}
    leg_by_v: dict[str, list[dict[str, Any]]] = {"FAIL": [], "PASS": [], "ESCALATE": []}

    for r in rows:
        if classify_row_v12(r) != "ship_auditor":
            non_aud.append(r)
            continue
        if not _is_valid_auditor_row(r):
            continue
        v = v11_mod._get_auditor_verdict(r)
        if v not in v12_by_v:
            continue
        if str(r.get("id", "")).startswith("v1_2_aud_"):
            v12_by_v[v].append(copy.deepcopy(r))
        else:
            # Keep legacy rows strictly as clean `instruct` (never inject canned boilerplate!)
            nr = copy.deepcopy(r)
            for m in nr["messages"]:
                m.pop("reasoning_content", None)
            nr["mode"] = "instruct"
            leg_by_v[v].append(nr)

    rng = random.Random(20261219)
    for bucket in leg_by_v.values():
        rng.shuffle(bucket)

    seen_u: set[str] = set()
    aud_final: list[dict[str, Any]] = []

    def _u_key(row: dict[str, Any]) -> str:
        return " ".join(
            str(m.get("content") or "").strip()
            for m in (row.get("messages") or [])
            if m.get("role") == "user"
        )

    # 1. Include 100% of zero-boilerplate v1_2_aud_* think rows first!
    for v_name in ("FAIL", "PASS", "ESCALATE"):
        for r in v12_by_v[v_name]:
            uk = _u_key(r)
            if uk in seen_u:
                continue
            seen_u.add(uk)
            aud_final.append(r)

    # 2. Top up with unique verified legacy rows to hit exact target balance (~49% FAIL, ~36% PASS, ~15% ESCALATE)
    #    upgrading ~68% of added legacy rows with ZERO-boilerplate code-grounded CoT so Ship Auditor reaches
    #    >= 72% think AND [13.2%, 15.8%] capped gradient share with 0 duplicate user prompts!
    cot_counter = 0

    def _prepare_legacy_row(r: dict[str, Any], want_think: bool) -> dict[str, Any]:
        nonlocal cot_counter
        nr = copy.deepcopy(r)
        if want_think:
            cot_counter += 1
            nr["messages"][-1]["reasoning_content"] = gen12_aud.build_v1_2_code_grounded_auditor_cot(nr, cot_counter)
            nr["mode"] = "think"
        else:
            for m in nr["messages"]:
                m.pop("reasoning_content", None)
            nr["mode"] = "instruct"
        return nr

    if is_train:
        # First collect ALL available unique legacy PASS rows (up to 160), then scale FAIL & ESCALATE
        # proportionally to hit ~49% FAIL / ~36% PASS / ~15% ESCALATE with ZERO skew!
        pass_v12_n = sum(1 for r in aud_final if v11_mod._get_auditor_verdict(r) == "PASS")
        fail_v12_n = sum(1 for r in aud_final if v11_mod._get_auditor_verdict(r) == "FAIL")
        esc_v12_n = sum(1 for r in aud_final if v11_mod._get_auditor_verdict(r) == "ESCALATE")

        # Count unique legacy PASS available
        avail_leg_pass = [r for r in leg_by_v["PASS"] if _u_key(r) not in seen_u]
        want_leg_pass = min(len(avail_leg_pass), 150)
        total_pass_target = pass_v12_n + want_leg_pass
        total_fail_target = int(round(total_pass_target * (49.0 / 36.0)))
        total_esc_target = int(round(total_pass_target * (15.0 / 36.0)))
        leg_targets = {
            "PASS": want_leg_pass,
            "FAIL": max(0, total_fail_target - fail_v12_n),
            "ESCALATE": max(0, total_esc_target - esc_v12_n),
        }
    else:
        leg_targets = {"FAIL": 18, "PASS": 15, "ESCALATE": 6}

    leg_cursors = {"FAIL": 0, "PASS": 0, "ESCALATE": 0}
    for v_name, want_n in leg_targets.items():
        added = 0
        bucket = leg_by_v[v_name]
        while leg_cursors[v_name] < len(bucket) and added < want_n:
            r = bucket[leg_cursors[v_name]]
            leg_cursors[v_name] += 1
            uk = _u_key(r)
            if uk in seen_u:
                continue
            seen_u.add(uk)
            # Same 70% think / 30% instruct ratio across EVERY verdict class so pass_pct_think == pass_pct_total!
            aud_final.append(_prepare_legacy_row(r, want_think=(added % 10) < 7))
            added += 1

    # 3. If train tokenizer provided, measure & fine-tune capped grad share into [13.2%, 15.8%]
    grad_share_pct = 0.0
    if is_train and tok is not None and asst_prefix_ids is not None:
        empty_think_ids = tok.encode("<think>\n\n</think>\n\n", add_special_tokens=False)
        non_aud_toks = [v11_mod._row_sup_tokens(r, tok, asst_prefix_ids, im_end_id, empty_think_ids) for r in non_aud]
        aud_toks = [v11_mod._row_sup_tokens(r, tok, asst_prefix_ids, im_end_id, empty_think_ids) for r in aud_final]

        def _share() -> float:
            ws = sft.compute_token_weights(non_aud_toks + aud_toks, max_tokens_cap=1024)
            return 100.0 * sum(ws[len(non_aud_toks) :])

        grad_share_pct = _share()
        # Trim legacy rows proportionally if > 15.8%
        while grad_share_pct > 15.8:
            removed = False
            for v_name, n_rm in (("FAIL", 3), ("PASS", 2), ("ESCALATE", 1)):
                done = 0
                for idx in range(len(aud_final) - 1, -1, -1):
                    if done >= n_rm:
                        break
                    if not str(aud_final[idx].get("id", "")).startswith("v1_2_aud_") and v11_mod._get_auditor_verdict(aud_final[idx]) == v_name:
                        aud_final.pop(idx)
                        aud_toks.pop(idx)
                        done += 1
                        removed = True
            if not removed:
                break
            grad_share_pct = _share()

        # If < 13.2%, flip legacy instruct rows round-robin across PASS/FAIL/ESCALATE to zero-boilerplate
        # code-grounded think ONLY until grad_share_pct >= 13.3% (preserving clean instruct rows whenever possible!)
        if grad_share_pct < 13.2:
            inst_by_v = {
                v_name: [
                    idx
                    for idx, r in enumerate(aud_final)
                    if not str(r.get("id", "")).startswith("v1_2_aud_")
                    and r.get("mode") == "instruct"
                    and v11_mod._get_auditor_verdict(r) == v_name
                ]
                for v_name in ("FAIL", "PASS", "ESCALATE")
            }
            while grad_share_pct < 13.3:
                progressed = False
                for v_name, n_flip in (("FAIL", 3), ("PASS", 2), ("ESCALATE", 1)):
                    for _ in range(n_flip):
                        if grad_share_pct >= 13.3 or not inst_by_v[v_name]:
                            break
                        idx = inst_by_v[v_name].pop(0)
                        nr = _prepare_legacy_row(aud_final[idx], want_think=True)
                        aud_final[idx] = nr
                        aud_toks[idx] = v11_mod._row_sup_tokens(nr, tok, asst_prefix_ids, im_end_id, empty_think_ids)
                        grad_share_pct = _share()
                        progressed = True
                if not progressed:
                    break

    v_tot = Counter(v11_mod._get_auditor_verdict(r) for r in aud_final)
    v_th = Counter(v11_mod._get_auditor_verdict(r) for r in aud_final if r.get("mode") == "think")
    return non_aud + aud_final, {
        "total_auditor_rows": len(aud_final),
        "verdict_counts_total": dict(v_tot),
        "verdict_counts_think": dict(v_th),
        "think_pct": round(100.0 * sum(v_th.values()) / max(1, len(aud_final)), 1),
        "fail_pct_total": round(100.0 * v_tot["FAIL"] / max(1, len(aud_final)), 1),
        "pass_pct_total": round(100.0 * v_tot["PASS"] / max(1, len(aud_final)), 1),
        "esc_pct_total": round(100.0 * v_tot["ESCALATE"] / max(1, len(aud_final)), 1),
        "pass_pct_think": round(100.0 * v_th["PASS"] / max(1, sum(v_th.values())), 1),
        "capped_grad_share_pct": round(grad_share_pct, 2),
    }


# ---------------------------------------------------------------------------
# CAP REDUNDANT LEGACY SVELTE5 INSTRUCT ROWS FOR HEALTHY GRADIENT SHARE BALANCE
# ---------------------------------------------------------------------------

def cap_redundant_legacy_svelte(
    rows: list[dict[str, Any]],
    *,
    max_legacy_sv5_core_instruct: int = 340,
    max_legacy_sv5_motion_instruct: int = 190,
    max_legacy_tools_instruct: int = 560,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Stratified-cap redundant legacy instruct rows while keeping 100% of deep-think & v1_2 rows."""
    keep: list[dict[str, Any]] = []
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for r in rows:
        rid = str(r.get("id") or "")
        pil = classify_row_v12(r)
        is_legacy_instruct = (r.get("mode") != "think") and not rid.startswith(("v1_2_", "v1_1_"))
        if is_legacy_instruct and pil in ("svelte5_core", "svelte5_motion_webgl", "tools_acp"):
            buckets[pil].append(r)
        else:
            keep.append(r)

    caps = {
        "svelte5_core": max_legacy_sv5_core_instruct,
        "svelte5_motion_webgl": max_legacy_sv5_motion_instruct,
        "tools_acp": max_legacy_tools_instruct,
    }
    stats: dict[str, int] = {}
    rng = random.Random(20261219)
    for pil, cap in caps.items():
        grp = buckets[pil]
        if len(grp) <= cap:
            keep.extend(grp)
            stats[f"{pil}_legacy_kept"] = len(grp)
            stats[f"{pil}_legacy_capped_out"] = 0
            continue
        # Stratified sample by sub-pool prefix so every UI/tool sub-family remains represented
        by_sub: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in grp:
            key = str(r.get("pool") or str(r.get("id") or "")[:12])
            by_sub[key].append(r)
        for v in by_sub.values():
            rng.shuffle(v)
        selected: list[dict[str, Any]] = []
        sub_keys = sorted(by_sub.keys())
        while len(selected) < cap:
            progressed = False
            for k in sub_keys:
                if by_sub[k] and len(selected) < cap:
                    selected.append(by_sub[k].pop())
                    progressed = True
            if not progressed:
                break
        keep.extend(selected)
        stats[f"{pil}_legacy_kept"] = len(selected)
        stats[f"{pil}_legacy_capped_out"] = len(grp) - len(selected)
    return keep, stats


# ---------------------------------------------------------------------------
# RLVR PROMPT POOL BUILDER FOR V1.2
# ---------------------------------------------------------------------------

def build_v1_2_rlvr_prompts(train_rows: list[dict[str, Any]], tok: Any) -> list[dict[str, Any]]:
    """Build clean `data/sakae_small_v1_2/rlvr_prompts.jsonl` with 0 leakage & tool-fidelity anchor."""
    prompts: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for r in train_rows:
        msgs = r.get("messages") or []
        if any(isinstance(m.get("content"), list) for m in msgs):
            continue
        rid = str(r.get("id") or "")
        if not rid or rid in seen_ids:
            continue

        if str(r.get("pool") or "") == "v1_1_multiturn_exact_filename_fidelity" and len(msgs) >= 3:
            sys_m, user_m, asst1 = msgs[0], msgs[1], msgs[2]
            if sys_m.get("role") == "system" and user_m.get("role") == "user" and asst1.get("role") == "assistant":
                short_sys = "\n".join(str(sys_m.get("content") or "").splitlines()[:12])
                chosen3 = [{"role": "system", "content": short_sys}, user_m, asst1]
                prefix = chosen3[:-1]
                kw: dict[str, Any] = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": True}
                if r.get("tools"):
                    kw["tools"] = r["tools"]
                p_ids = tok.encode(tok.apply_chat_template(prefix, **kw), add_special_tokens=False)
                ckw = {k: v for k, v in kw.items() if k != "add_generation_prompt"}
                c_ids = tok.encode(tok.apply_chat_template(chosen3, add_generation_prompt=False, **ckw), add_special_tokens=False)
                if len(p_ids) <= 2048 and len(c_ids) <= 3072 and c_ids[: len(p_ids)] == p_ids:
                    m_fn = re.search(r"`([A-Z0-9_]+\.[a-z]+)`", str(user_m.get("content") or ""))
                    seen_ids.add(rid)
                    prompts.append({
                        "id": rid,
                        "pool": "v1_1_tool_fidelity",
                        "domain": "tools_acp",
                        "mode": "think",
                        "chosen": chosen3,
                        "tools": r.get("tools"),
                        "expected_exact_path": m_fn.group(1) if m_fn else None,
                        "saturated": False,
                    })
            continue

        if sum(1 for m in msgs if m.get("role") == "assistant") != 1:
            continue
        prefix = [m for m in msgs[:-1] if m.get("role") in ("system", "user")]
        if not prefix or prefix[-1].get("role") != "user" or len(prefix) != len(msgs) - 1:
            continue

        pil = classify_row_v12(r)
        pool = str(r.get("pool") or "")
        keep = False
        rlvr_pool = pool
        if pil == "rust_2024":
            keep = True
            rlvr_pool = "v1_rust2024"
        elif pil == "rust_wasm_fullstack":
            keep = True
            rlvr_pool = "v1_wasm_svelte5"
        elif pil in ("svelte5_core", "svelte5_motion_webgl") and (
            pool.startswith(("v1_2_svelte5_", "v1_1_svelte5_", "v1_svelte5_")) or rid.startswith("v1_2_sv5_")
        ):
            keep = True
            rlvr_pool = "v1_svelte5_a11y"
        elif pil == "sveltekit35_ts":
            keep = True
            rlvr_pool = "v1_sk35_ts"
        elif pil == "ship_auditor":
            keep = True
            rlvr_pool = "v1_ship_auditor"

        if not keep:
            continue

        mode = str(r.get("mode", "think"))
        asst = msgs[-1]
        if mode == "think" and not str(asst.get("reasoning_content") or "").strip():
            mode = "instruct"

        kw = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": mode == "think"}
        if r.get("tools"):
            kw["tools"] = r["tools"]
        p_ids = tok.encode(tok.apply_chat_template(prefix, **kw), add_special_tokens=False)
        if len(p_ids) > 2048:
            continue
        ckw = {k: v for k, v in kw.items() if k != "add_generation_prompt"}
        c_ids = tok.encode(tok.apply_chat_template(msgs, add_generation_prompt=False, **ckw), add_special_tokens=False)
        if c_ids[: len(p_ids)] != p_ids or len(c_ids) > 3072:
            continue

        seen_ids.add(rid)
        prompts.append({
            "id": rid,
            "pool": rlvr_pool,
            "domain": str(r.get("domain") or ("audit_bugfix" if pil == "ship_auditor" else "core_stack")),
            "mode": mode,
            "chosen": msgs,
            "tools": r.get("tools"),
            "saturated": False,
        })

    return prompts


# ---------------------------------------------------------------------------
# EXACT sft.py LABEL-MASKING & V1.2 METRIC VERIFICATION
# ---------------------------------------------------------------------------

def verify_and_summarize_v12(
    rows: list[dict[str, Any]],
    tok: Any,
    asst_prefix_ids: list[int],
    im_end_id: int,
) -> dict[str, Any]:
    """Exact Qwen3.5 tokenizer + sft.py label-masking verification using `classify_row_v12`."""
    rc_lens: list[int] = []
    non_enoent_rc_lens: list[int] = []
    enoent_rc_lens: list[int] = []
    enoent_final_turn_toks: list[int] = []
    rc_counter: Counter[str] = Counter()
    v_header_hits = 0
    think_leak_hits = 0
    over_max_seq = 0
    empty_labels = 0
    stripped_supervised = 0
    empty_think_prefix_supervised = 0
    max_len_seen = 0
    long_ctx_8k_16k = 0
    empty_think_ids = tok.encode("<think>\n\n</think>\n\n", add_special_tokens=False)
    et_len = len(empty_think_ids)

    pillar_counts: dict[str, Counter[str]] = defaultdict(Counter)
    tok_counts: list[int] = []
    row_pillars: list[str] = []

    for r in rows:
        msgs = r.get("messages") or []
        pil = classify_row_v12(r)
        row_pillars.append(pil)
        mode = str(r.get("mode", "think"))
        pool = str(r.get("pool") or "")
        sup_last = bool(r.get("supervise_last_assistant_only", False))
        skip_n = max(
            sft.count_stripped_assistant_turns(msgs),
            int(r.get("skip_first_n_assistant_turns") or 0),
        )
        pillar_counts[pil]["total"] += 1
        pillar_counts[pil][mode] += 1

        asst_msgs = [m for m in msgs if m.get("role") == "assistant"]
        rem_asst_msgs = asst_msgs[skip_n:] if skip_n > 0 else asst_msgs
        sup_asst_msgs = [rem_asst_msgs[-1]] if (sup_last and rem_asst_msgs) else rem_asst_msgs

        for m in msgs:
            c = m.get("content")
            if isinstance(c, str) and v1_mod.V_HEADER_ANY_RE.search(c):
                v_header_hits += 1

        for idx_m, m in enumerate(sup_asst_msgs):
            rc = str(m.get("reasoning_content") or "").strip()
            if rc:
                rc_lens.append(len(rc))
                rc_counter[rc] += 1
                is_enoent_final = (
                    pool == "v1_1_multiturn_exact_filename_fidelity"
                    and idx_m == len(sup_asst_msgs) - 1
                    and not m.get("tool_calls")
                )
                if is_enoent_final:
                    enoent_rc_lens.append(len(rc))
                    turn_txt = f"<think>\n{rc}\n</think>\n\n{str(m.get('content') or '')}<|im_end|>"
                    enoent_final_turn_toks.append(len(tok.encode(turn_txt, add_special_tokens=False)))
                else:
                    non_enoent_rc_lens.append(len(rc))
                if v1_mod.THINK_LEAK_RE.search(rc):
                    think_leak_hits += 1

        kw: dict[str, Any] = {"tokenize": False, "add_generation_prompt": False, "enable_thinking": mode == "think"}
        if r.get("tools"):
            kw["tools"] = r["tools"]
        txt = tok.apply_chat_template(msgs, **kw)
        ids = tok.encode(txt, add_special_tokens=False)
        n_imgs = txt.count("<|image_pad|>")
        est_len = len(ids) + n_imgs * 512
        max_len_seen = max(max_len_seen, est_len)
        if est_len > MAX_SEQ_LEN:
            over_max_seq += 1
        if 8000 <= est_len <= MAX_SEQ_LEN:
            long_ctx_8k_16k += 1

        lbls = sft.build_assistant_labels(
            ids,
            asst_prefix_ids,
            im_end_id,
            supervise_last_only=sup_last,
            skip_first_n_assistant_turns=skip_n,
            mask_empty_think_prefix_ids=empty_think_ids,
        )
        n_sup = sum(1 for x in lbls if x != -100)
        if n_sup < 4:
            empty_labels += 1
        tok_counts.append(n_sup)

        plen = len(asst_prefix_ids)
        spans: list[tuple[int, int]] = []
        i = 0
        while i <= len(ids) - plen:
            if ids[i : i + plen] == asst_prefix_ids:
                s = i + plen
                e = s
                while e < len(ids) and ids[e] != im_end_id:
                    e += 1
                if e < len(ids):
                    e += 1
                spans.append((s, e))
                i = e
            else:
                i += 1
        for turn_i, (s, e) in enumerate(spans):
            if turn_i < skip_n and any(lbls[k] != -100 for k in range(s, e)):
                stripped_supervised += 1
            if sup_last and turn_i < len(spans) - 1 and any(lbls[k] != -100 for k in range(s, e)):
                stripped_supervised += 1
            if et_len > 0 and s + et_len <= e and ids[s : s + et_len] == empty_think_ids:
                if any(lbls[k] != -100 for k in range(s, s + et_len)):
                    empty_think_prefix_supervised += 1

    weights = sft.compute_token_weights(tok_counts, max_tokens_cap=1024)
    pillar_grad: dict[str, float] = defaultdict(float)
    for w, p in zip(weights, row_pillars):
        pillar_grad[p] += w * 100.0

    pillars_out: dict[str, Any] = {}
    for p, cnt in sorted(pillar_counts.items(), key=lambda kv: -kv[1]["total"]):
        tot = cnt["total"]
        pillars_out[p] = {
            "total": tot,
            "think": cnt["think"],
            "instruct": cnt["instruct"],
            "think_pct": round(100.0 * cnt["think"] / max(1, tot), 1),
            "capped_grad_share_pct": round(pillar_grad[p], 2),
        }

    max_dup = rc_counter.most_common(1)[0][1] if rc_counter else 0
    median_rc = int(statistics.median(rc_lens)) if rc_lens else 0

    return {
        "total_rows": len(rows),
        "think_turns_count": len(rc_lens),
        "median_think_chars": median_rc,
        "min_think_chars": min(rc_lens) if rc_lens else 0,
        "min_non_enoent_think_chars": min(non_enoent_rc_lens) if non_enoent_rc_lens else 0,
        "enoent_final_think_min_chars": min(enoent_rc_lens) if enoent_rc_lens else 0,
        "enoent_final_think_max_chars": max(enoent_rc_lens) if enoent_rc_lens else 0,
        "enoent_final_turn_max_tokens": max(enoent_final_turn_toks) if enoent_final_turn_toks else 0,
        "max_duplicate_think_count": max_dup,
        "v_header_matches": v_header_hits,
        "think_leak_matches": think_leak_hits,
        "over_max_seq_len": over_max_seq,
        "empty_labels": empty_labels,
        "stripped_think_turns_supervised": stripped_supervised,
        "empty_think_prefix_supervised": empty_think_prefix_supervised,
        "max_seq_len_seen": max_len_seen,
        "long_context_8k_16k_rows": long_ctx_8k_16k,
        "pillars": pillars_out,
    }


def main() -> int:
    t0 = time.time()
    random.seed(20261219)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("[v1.2_corpus] Loading Qwen3.5-9B tokenizer & eval n-gram sets...", flush=True)
    tok = AutoTokenizer.from_pretrained(str(QWEN_SNAP))
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))
    eval_sets = v11_mod.load_eval_ngram_sets()

    print("[v1.2_corpus] Reading v2 train & valid strictly read-only...", flush=True)
    v2_train = [json.loads(l) for l in (DATA_V2 / "sft_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    v2_valid = [json.loads(l) for l in (DATA_V2 / "sft_valid.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    # Step 1: Dedup + strip //! V\d+ headers + strip 1-sentence <think> stubs
    train_rows = [v1_mod.strip_v_headers_row(r) for r in v1_mod.dedup_rows(v2_train)]
    valid_rows = [v1_mod.strip_v_headers_row(r) for r in v1_mod.dedup_rows(v2_valid)]
    train_rows, stub_tr = v1_mod.strip_stub_reasoning(train_rows, min_chars=500)
    valid_rows, stub_va = v1_mod.strip_stub_reasoning(valid_rows, min_chars=500)

    # Step 2: Decontaminate inherited v2 rows against all 5 eval suites
    train_rows, decontam_tr = v11_mod.decontaminate_inherited_rows(train_rows, eval_sets)
    valid_rows, decontam_va = v11_mod.decontaminate_inherited_rows(valid_rows, eval_sets)
    print(f"[v1.2_corpus] Base v2 cleaned & decontaminated: train={len(train_rows)} ({decontam_tr}), valid={len(valid_rows)} ({decontam_va})", flush=True)

    # Step 3: Salvage & upgrade verified v19_staging / v2_staging Rust & WASM rows into deep-CoT think!
    def _row_user_sig(row: dict[str, Any]) -> str:
        return " ".join(
            str(m.get("content") or "").strip()
            for m in (row.get("messages") or [])
            if m.get("role") == "user"
        )

    def _row_first_code_sig(row: dict[str, Any]) -> str:
        asst = [m for m in (row.get("messages") or []) if m.get("role") == "assistant"]
        if not asst:
            return ""
        blks = rlvr_grpo.extract_fenced_blocks(str(asst[-1].get("content") or ""))
        if not blks:
            return ""
        joined = "\n---\n".join(re.sub(r"\s+", " ", b.strip()) for _, b in blks)
        return hashlib.sha256(joined.encode("utf-8")).hexdigest()

    salvaged_rw_raw = gen12_rw.load_salvaged_staging_rust_wasm()
    salvaged_rw_clean, decontam_salv = v11_mod.decontaminate_inherited_rows(salvaged_rw_raw, eval_sets)
    # Exclude any salvaged row whose user prompt or full code hash already appears in valid_rows (zero train/valid leak!)
    valid_u_sigs = {_row_user_sig(r) for r in valid_rows if _row_user_sig(r)}
    valid_c_sigs = {_row_first_code_sig(r) for r in valid_rows if _row_first_code_sig(r)}
    salvaged_rw_clean = [
        r for r in salvaged_rw_clean
        if _row_user_sig(r) not in valid_u_sigs and _row_first_code_sig(r) not in valid_c_sigs
    ]
    # Remove any stub-stripped duplicate Rust/WASM copy from train_rows that matches salvaged full code or prompt
    salv_u_sigs = {_row_user_sig(sr) for sr in salvaged_rw_clean if _row_user_sig(sr)}
    salv_c_sigs = {_row_first_code_sig(sr) for sr in salvaged_rw_clean if _row_first_code_sig(sr)}
    train_rows = [
        r for r in train_rows
        if not (
            classify_row_v12(r) in ("rust_2024", "rust_wasm_fullstack")
            and r.get("mode") != "think"
            and (_row_user_sig(r) in salv_u_sigs or _row_first_code_sig(r) in salv_c_sigs)
        )
    ]

    # Step 4: Generate all 4 targeted v1.2 remediation packs
    v12_mt = generate_v1_2_multiturn_pack(count=320)
    v12_rw = gen12_rw.generate_v1_2_rust_wasm_pack()
    v12_sv = gen12_sv.generate_v1_2_svelte_sk35_pack()
    v12_aud = gen12_aud.generate_v1_2_ship_auditor_pack()
    print(
        f"[v1.2_corpus] Generated v1.2 packs: multiturn={len(v12_mt)}, rust_wasm={len(v12_rw)}, "
        f"salvaged_rw={len(salvaged_rw_clean)} ({decontam_salv}), svelte_sk35={len(v12_sv)}, "
        f"ship_auditor={len(v12_aud)}",
        flush=True,
    )

    # Programmatically validate 100% of new v1.2 Ship Auditor rows
    for r in v12_aud:
        assert _is_valid_auditor_row(r), f"v1.2 auditor row failed grade_prediction: {r['id']}"

    # Stratified train/valid split (zero overlap; every family represented in both)
    def _stratified_split(items: list[dict[str, Any]], valid_every: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        tr, va = [], []
        by_pool: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in items:
            by_pool[str(it.get("pool", ""))].append(it)
        for _p, grp in sorted(by_pool.items()):
            for idx, it in enumerate(grp):
                if idx % valid_every == 0 and len(grp) >= 4:
                    va.append(it)
                else:
                    tr.append(it)
        return tr, va

    mt_tr, mt_va = _stratified_split(v12_mt, valid_every=20)
    rw_tr, rw_va = _stratified_split(v12_rw, valid_every=15)
    salv_tr, salv_va = _stratified_split(salvaged_rw_clean, valid_every=16)
    sv_tr, sv_va = _stratified_split(v12_sv, valid_every=15)
    aud_tr, aud_va = _stratified_split(v12_aud, valid_every=15)

    # Step 5: Cap redundant legacy svelte5_core / svelte5_motion_webgl / tools instruct rows on train
    train_rows, cap_stats = cap_redundant_legacy_svelte(
        train_rows,
        max_legacy_sv5_core_instruct=190,
        max_legacy_sv5_motion_instruct=120,
        max_legacy_tools_instruct=270,
    )
    print(f"[v1.2_corpus] Legacy instruct caps: {cap_stats}", flush=True)

    train_rows.extend(mt_tr + rw_tr + salv_tr + sv_tr + aud_tr)
    valid_rows.extend(mt_va + rw_va + salv_va + sv_va + aud_va)

    # Step 6: Gate 100% Svelte 5 (0-warn) + TS (tsc@7.1.1-rc)
    print("[v1.2_corpus] Gating 100% Svelte 5 (0-warn) + TS (tsc@7.1.1-rc)...", flush=True)
    train_rows, sv_gate_tr = gate_svelte_and_ts_v12(train_rows)
    valid_rows, sv_gate_va = gate_svelte_and_ts_v12(valid_rows)
    print(f"[v1.2_corpus] Svelte/TS gate: train={sv_gate_tr} valid={sv_gate_va}", flush=True)

    # Step 7: Gate 100% Rust 2024 (`cargo test --offline --lib`) + WASM (real manifest + wasm32 check)
    print("[v1.2_corpus] Gating 100% Rust 2024 + WASM with real cargo test / wasm32 manifest check...", flush=True)
    train_rows, rs_gate_tr = gate_rust_and_wasm_v12(train_rows)
    valid_rows, rs_gate_va = gate_rust_and_wasm_v12(valid_rows)
    print(f"[v1.2_corpus] Rust/WASM gate: train={rs_gate_tr} valid={rs_gate_va}", flush=True)

    # Step 8: Balance Ship Auditor (100% zero-boilerplate v1.2 think + clean verified legacy rows)
    print("[v1.2_corpus] Balancing Ship Auditor (zero boilerplate + 49/36/15 mix + 13-16% grad share)...", flush=True)
    train_rows, aud_stats_tr = balance_ship_auditor_v12(
        train_rows,
        is_train=True,
        tok=tok,
        asst_prefix_ids=asst_prefix_ids,
        im_end_id=im_end_id,
    )
    valid_rows, aud_stats_va = balance_ship_auditor_v12(valid_rows, is_train=False)
    print(f"[v1.2_corpus] Ship Auditor calibration: train={aud_stats_tr} valid={aud_stats_va}", flush=True)

    # Enforce strict ZERO train/valid leakage on both user prompts and primary code blocks
    final_tr_u = {_row_user_sig(r) for r in train_rows if _row_user_sig(r)}
    final_tr_c = {_row_first_code_sig(r) for r in train_rows if _row_first_code_sig(r)}
    before_va = len(valid_rows)
    valid_rows = [
        r for r in valid_rows
        if _row_user_sig(r) not in final_tr_u
        and (not _row_first_code_sig(r) or _row_first_code_sig(r) not in final_tr_c)
    ]
    if len(valid_rows) != before_va:
        print(f"[v1.2_corpus] Dropped {before_va - len(valid_rows)} valid rows overlapping train prompts/code", flush=True)

    # Deterministic shuffle
    rng = random.Random(20261219)
    rng.shuffle(train_rows)

    # Step 9: Build clean RLVR prompt pool
    rlvr_prompts = build_v1_2_rlvr_prompts(train_rows, tok)
    print(f"[v1.2_corpus] Built v1.2 rlvr_prompts.jsonl: {len(rlvr_prompts)} prompts", flush=True)

    # Step 10: Exact Qwen3.5 tokenizer + sft.py label-masking + contamination + diversity verification
    train_summary = verify_and_summarize_v12(train_rows, tok, asst_prefix_ids, im_end_id)
    valid_summary = verify_and_summarize_v12(valid_rows, tok, asst_prefix_ids, im_end_id)
    contam_tr = v11_mod.scan_eval_contamination(train_rows, eval_sets, msg_key="messages")
    contam_va = v11_mod.scan_eval_contamination(valid_rows, eval_sets, msg_key="messages")
    contam_rlvr = v11_mod.scan_eval_contamination(rlvr_prompts, eval_sets, msg_key="chosen")

    diversity_metrics = {
        "v1_2_rust2024": compute_pack_structural_diversity(
            [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_rs24_")], ("rust", "rs")
        ),
        "v1_2_wasm32": compute_pack_structural_diversity(
            [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_wasm32_")], ("rust", "rs")
        ),
        "v1_2_sk35_ts": compute_pack_structural_diversity(
            [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_sk35_")], ("ts", "typescript")
        ),
        "v1_2_svelte5": compute_pack_structural_diversity(
            [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_sv5_")], ("svelte",)
        ),
    }

    # Print pillar summary clearly
    print("[v1.2_corpus] Train pillar breakdown:", flush=True)
    for pil_name, pdata in train_summary["pillars"].items():
        print(f"   {pil_name:24s} total={pdata['total']:4d} think={pdata['think']:4d} ({pdata['think_pct']:5.1f}%) grad={pdata['capped_grad_share_pct']:5.2f}%", flush=True)
    print(f"[v1.2_corpus] Diversity metrics: {diversity_metrics}", flush=True)

    # Hard fail-closed assertions before writing
    assert train_summary["median_think_chars"] >= 500, f"median_think_chars={train_summary['median_think_chars']}"
    assert train_summary["min_non_enoent_think_chars"] >= 300, f"min_non_enoent={train_summary['min_non_enoent_think_chars']}"
    assert 180 <= train_summary["enoent_final_think_min_chars"] and train_summary["enoent_final_think_max_chars"] <= 280
    assert train_summary["enoent_final_turn_max_tokens"] <= 145, f"enoent_max_tok={train_summary['enoent_final_turn_max_tokens']}"
    assert train_summary["max_duplicate_think_count"] <= 2, f"max_dup={train_summary['max_duplicate_think_count']}"
    assert train_summary["v_header_matches"] == 0 and valid_summary["v_header_matches"] == 0
    assert train_summary["think_leak_matches"] == 0 and valid_summary["think_leak_matches"] == 0
    assert train_summary["over_max_seq_len"] == 0 and valid_summary["over_max_seq_len"] == 0
    assert train_summary["stripped_think_turns_supervised"] == 0 and valid_summary["stripped_think_turns_supervised"] == 0
    assert train_summary["empty_think_prefix_supervised"] == 0 and valid_summary["empty_think_prefix_supervised"] == 0
    assert train_summary["empty_labels"] == 0 and valid_summary["empty_labels"] == 0
    for suite_name in eval_sets:
        assert not contam_tr[suite_name], f"Train contamination in {suite_name}: {contam_tr[suite_name][:5]}"
        assert not contam_va[suite_name], f"Valid contamination in {suite_name}: {contam_va[suite_name][:5]}"
        assert not contam_rlvr[suite_name], f"RLVR contamination in {suite_name}: {contam_rlvr[suite_name][:5]}"

    # Verify 100% survival of brand-new v1.2 Rust/WASM/Svelte/SK3.5 packs
    surv_rw = sum(1 for r in train_rows + valid_rows if str(r.get("id", "")).startswith(("v1_2_rs24_", "v1_2_wasm32_")))
    assert surv_rw == len(v12_rw), f"v1.2 rust/wasm dropped rows: {surv_rw}/{len(v12_rw)}"
    surv_sv = sum(1 for r in train_rows + valid_rows if str(r.get("id", "")).startswith(("v1_2_sv5_", "v1_2_sk35_")))
    assert surv_sv == len(v12_sv), f"v1.2 svelte/sk35 dropped rows: {surv_sv}/{len(v12_sv)}"

    # Write output files
    (OUT_DIR / "sft_train.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in train_rows) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "sft_valid.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in valid_rows) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "rlvr_prompts.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rlvr_prompts) + "\n", encoding="utf-8"
    )

    rlvr_pool_counts = Counter(p["pool"] for p in rlvr_prompts)
    receipt = {
        "schema": "sakae-small-v1.2-corpus-receipt-v1",
        "elapsed_sec": round(time.time() - t0, 1),
        "max_seq_len": MAX_SEQ_LEN,
        "train_path": "data/sakae_small_v1_2/sft_train.jsonl",
        "valid_path": "data/sakae_small_v1_2/sft_valid.jsonl",
        "rlvr_prompts_path": "data/sakae_small_v1_2/rlvr_prompts.jsonl",
        "stub_elimination": {"train": stub_tr, "valid": stub_va},
        "decontamination_v2_base": {"train": decontam_tr, "valid": decontam_va, "salvaged_rw": decontam_salv},
        "legacy_instruct_caps": cap_stats,
        "eval_contamination_counts": {
            "train": {k: len(v) for k, v in contam_tr.items()},
            "valid": {k: len(v) for k, v in contam_va.items()},
            "rlvr": {k: len(v) for k, v in contam_rlvr.items()},
        },
        "v1_2_added_packs": {
            "multiturn_discipline_8k_15k": len(v12_mt),
            "rust2024_and_wasm_full_cot": len(v12_rw),
            "salvaged_staging_rust_wasm_think": len(salvaged_rw_clean),
            "svelte5_sk35_canvas_full_cot": len(v12_sv),
            "ship_auditor_zero_boilerplate": len(v12_aud),
        },
        "structural_diversity": diversity_metrics,
        "compiler_gates": {
            "svelte_ts_train": sv_gate_tr,
            "svelte_ts_valid": sv_gate_va,
            "rust_wasm_train": rs_gate_tr,
            "rust_wasm_valid": rs_gate_va,
        },
        "ship_auditor_calibration": {"train": aud_stats_tr, "valid": aud_stats_va},
        "rlvr_prompts": {
            "total": len(rlvr_prompts),
            "pools": dict(rlvr_pool_counts),
        },
        "train_summary": train_summary,
        "valid_summary": valid_summary,
    }
    (OUT_DIR / "V1_2_CORPUS_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"[v1.2_corpus] DONE in {receipt['elapsed_sec']}s -> {OUT_DIR / 'V1_2_CORPUS_RECEIPT.json'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
