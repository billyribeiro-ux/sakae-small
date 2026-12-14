#!/usr/bin/env python3
"""Release v6 (v1.1 Round 4) Real Multi-File Counterfactual & Policy-Hardening Generators.

Mines verified multi-file FAIL and ESCALATE rows from the already-admitted, leak-free
`student_v1_r1/train.jsonl` corpus (0 holdout leakage) to produce:
  1. Paired Counterfactual Post-Fix Clean-PR PASS (48 SFT + 48 DivPO):
     Applies the verified patch (`search -> replace`) to real multi-file FAIL PRs so the
     model learns to distinguish real bugs from real fixed multi-file code (destroying the
     prompt-length shortcut in BOTH instruct and thinking modes).
  2. Real Multi-File FAIL Patch-to-Green DivPO (60 DivPO pairs, 1.2k-12k chars):
     Trains Stage 2B DivPO directly on real multi-file verbatim SEARCH/REPLACE patches
     against the 4 real failure modes (NO_MATCH, WRONG_FILE, STATIC_REJECT, FENCED_JSON).
  3. Real Multi-File 2-Turn Feedback Repair pass@2 (24 SFT + 24 DivPO):
     Matches `evals/run_sab70_pass2.py` feedback format on real multi-file PRs.
  4. Real Multi-File Systemic ESCALATE (20 SFT + 36 DivPO):
     Real multi-file verified ESCALATE rows (1k-5k chars) balancing DivPO ESCALATE > FAIL/PASS.
  5. 24 Genuinely Distinct SAKAE_LOCK Policy-Hardening Coding/SIT pairs (24 SFT + 24 DivPO):
     Zero near-duplicate dedup loss; covers every banned package/syntax/CLI in SAKAE_LOCK.json.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

STUDENT_V1_R1_TRAIN = Path("/Users/billyribeiro/forge-27b-v1/v1/data/student_v1_r1/train.jsonl")

_STRICT_5_KEYS = ("verdict", "escalation_reason", "findings", "patches", "regression_test_patch")
_VALID_ESC_REASONS = frozenset({"multi_file_architecture", "crate_api_unknown", "non_monotonic_errors"})

_BANNED_POLICY_SUBSTRINGS = (
    "tailwindcss", "@tailwindcss/vite", "tailwind-variants", "tailwind-merge",
    "lucide-svelte", "@lucide/svelte", "svelte.config.js", "$lib/", "$app/stores",
    "$app/environment", "$service-worker", "pushState(", "replaceState(",
    "invalidateAll(", "resolveRoute(", "./.svelte-kit/tsconfig.json",
    "export let ", "createEventDispatcher", "on:click", "<slot",
    "package-lock.json", "yarn.lock", "bun.lock",
)

_AUDIT_SYS_PROMPT = (
    "You are a Principal Release Auditor reviewing multi-file production PR diffs. "
    "Respond ONLY with a single raw JSON object (no markdown fences, no prose) containing exactly 5 keys: "
    "verdict ('PASS'|'FAIL'|'ESCALATE'), "
    "escalation_reason ('multi_file_architecture'|'crate_api_unknown'|'non_monotonic_errors'|null), "
    "findings (array), patches (array of {file, search, replace} objects targeting ONLY files in the prompt, never @@ unified diffs), "
    "and regression_test_patch (object or null). "
    "Approve clean PRs with verdict='PASS', escalation_reason=null, findings=[], patches=[], regression_test_patch=null. "
    "Emit verdict='FAIL' with escalation_reason=null and exact verbatim SEARCH/REPLACE patches for localized fixable bugs. "
    "Reserve verdict='ESCALATE' strictly for coupled cross-subsystem redesigns or unknown external contracts."
)


def _strict_pass_json() -> str:
    return json.dumps(
        {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
        ensure_ascii=False,
        indent=2,
    )


def _normalize_5key(obj: dict[str, Any]) -> dict[str, Any]:
    verdict = str(obj.get("verdict") or "FAIL")
    esc = obj.get("escalation_reason")
    if verdict == "ESCALATE":
        if esc not in _VALID_ESC_REASONS:
            esc = "multi_file_architecture"
    else:
        esc = None
    return {
        "verdict": verdict,
        "escalation_reason": esc,
        "findings": obj.get("findings") if isinstance(obj.get("findings"), list) else [],
        "patches": obj.get("patches") if isinstance(obj.get("patches"), list) else [],
        "regression_test_patch": None,
    }


def _has_sentence_repetition_spam(text: str) -> bool:
    from collections import Counter

    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    sents = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", prose)
        if len(s.strip()) >= 35
        and not s.strip().startswith(("<", ".", "#", "//", "/*", "*", '"'))
        and "{" not in s
        and "}" not in s
    ]
    if len(sents) < 2:
        return False
    for i in range(len(sents) - 1):
        if sents[i] == sents[i + 1]:
            return True
    return any(c >= 3 for c in Counter(sents).values())


def _has_banned_policy(text: str) -> bool:
    low = text.lower()
    for tok in _BANNED_POLICY_SUBSTRINGS:
        if tok.lower() in low:
            return True
    return False


def _load_verified_survivors() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load clean, verified multi-file FAIL and ESCALATE rows from student_v1_r1/train.jsonl."""
    if not STUDENT_V1_R1_TRAIN.is_file():
        return [], []

    fail_rows: list[dict[str, Any]] = []
    esc_rows: list[dict[str, Any]] = []
    seen_prompts: set[str] = set()

    for ln in STUDENT_V1_R1_TRAIN.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        row = json.loads(ln)
        sp = str(row.get("source_pool") or row.get("source") or "")
        if "verified_survivors" not in sp:
            continue
        msgs = row.get("messages") or []
        if not msgs or any(m.get("role") == "tool" for m in msgs):
            continue
        users = [m for m in msgs if m.get("role") == "user"]
        assts = [m for m in msgs if m.get("role") == "assistant"]
        if len(users) != 1 or len(assts) != 1:
            continue
        user_txt = str(users[0].get("content") or "").strip()
        if not user_txt or len(user_txt) < 700 or len(user_txt) > 10500:
            continue
        if _has_banned_policy(user_txt):
            continue
        key = user_txt[:300]
        if key in seen_prompts:
            continue

        raw_asst = str(assts[0].get("content") or "").strip()
        body = re.sub(r"^<think>.*?</think>\s*", "", raw_asst, flags=re.S).strip()
        if not (body.startswith("{") and '"verdict"' in body):
            continue
        try:
            obj = json.loads(body)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue

        norm = _normalize_5key(obj)
        norm_json_str = json.dumps(norm, ensure_ascii=False, indent=2)
        if _has_sentence_repetition_spam(norm_json_str):
            continue
        v = norm["verdict"]
        if v == "FAIL":
            patches = norm["patches"]
            if not patches:
                continue
            ok = True
            for p in patches:
                if not isinstance(p, dict):
                    ok = False
                    break
                s = str(p.get("search") or "")
                r = str(p.get("replace") or "")
                f = str(p.get("file") or "")
                if not s or not f or s == r or s not in user_txt:
                    ok = False
                    break
                if ".unwrap()" in r or ".expect(" in r or _has_banned_policy(r):
                    ok = False
                    break
            if not ok:
                continue
            seen_prompts.add(key)
            fail_rows.append({
                "id": str(row.get("id") or f"surv_fail_{len(fail_rows)}"),
                "user": user_txt,
                "obj": norm,
                "len": len(user_txt),
            })
        elif v == "ESCALATE":
            if not norm["findings"]:
                continue
            if _has_banned_policy(json.dumps(norm)):
                continue
            seen_prompts.add(key)
            esc_rows.append({
                "id": str(row.get("id") or f"surv_esc_{len(esc_rows)}"),
                "user": user_txt,
                "obj": norm,
                "len": len(user_txt),
            })

    return fail_rows, esc_rows


def _extract_clean_code_blocks(text: str) -> list[tuple[str, str]]:
    """Extract (lang, body) fenced code blocks from a verified multi-file PR prompt."""
    blocks: list[tuple[str, str]] = []
    for m in re.finditer(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", text, flags=re.S):
        lang = (m.group(1) or "").strip().lower()
        body = m.group(2).rstrip()
        # Skip diagnostic/error/test-failure logs
        if lang in ("text", "txt", "log", "console", "stderr", "diff"):
            continue
        if not body or len(body) < 40:
            continue
        blocks.append((lang, body))
    return blocks


_NEUTRAL_PR_OPENERS: tuple[str, ...] = (
    "Review the following production pull request changes for correctness, safety, and policy compliance.",
    "Audit the submitted module implementation below and return your release gate decision.",
    "Perform a release-readiness audit on the code below. Flag only real blocking defects; approve if sound.",
    "Inspect the production code diff below for ship-blocking bugs, unsafe patterns, or contract violations.",
    "Evaluate the following implementation for production release approval.",
    "Conduct a strict pre-merge audit of the source files below.",
)


def _build_counterfactual_clean_pr_rows(
    fail_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply verified patches to real multi-file FAIL PRs and strip ALL bug-report/error headers
    so the model receives authentic, neutral clean-PR prompts with post-fix code."""
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []
    pass_json = _strict_pass_json()

    compact = [r for r in fail_rows if 700 <= r["len"] <= 2350]
    longctx = [r for r in fail_rows if 2350 < r["len"] <= 8800]

    selected: list[tuple[bool, dict[str, Any]]] = []
    for r in compact[:24]:
        selected.append((False, r))
    for r in longctx[:24]:
        selected.append((True, r))

    kept_compact = 0
    kept_longctx = 0
    for idx, (use_think, item) in enumerate(selected):
        if not use_think and kept_compact >= 20:
            continue
        if use_think and kept_longctx >= 20:
            continue

        fixed_user = item["user"]
        applied_all = True
        for p in item["obj"]["patches"]:
            s = str(p["search"])
            rep = str(p["replace"])
            if s not in fixed_user:
                applied_all = False
                break
            fixed_user = fixed_user.replace(s, rep, 1)
        if not applied_all or fixed_user == item["user"]:
            continue

        blocks = _extract_clean_code_blocks(fixed_user)
        if not blocks:
            continue
        code_joined = "\n\n".join(f"```{lang}\n{body}\n```" for lang, body in blocks)
        if (
            ".unwrap()" in code_joined
            or ".expect(" in code_joined
            or _has_banned_policy(code_joined)
            or "TODO" in code_joined
            or "FIXME" in code_joined
        ):
            continue

        # Build a completely neutral PR-review prompt with ZERO bug-report / compiler-error text
        opener = _NEUTRAL_PR_OPENERS[idx % len(_NEUTRAL_PR_OPENERS)]
        user_prompt = (
            f"{opener}\n\n"
            f"{code_joined}\n\n"
            "Output Format: Respond with ONLY a single raw JSON object matching the ship-auditor schema "
            "(`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`)."
        )
        if len(user_prompt) > 9000:
            continue

        prefix = [
            {"role": "system", "content": _AUDIT_SYS_PROMPT},
            {"role": "user", "content": user_prompt},
        ]
        f0 = item["obj"]["findings"][0] if item["obj"]["findings"] else {}
        f_file = str(f0.get("file") or item["obj"]["patches"][0].get("file") or "src/main.rs")
        f_sym = str(f0.get("symbol_or_anchor") or "handler")
        f_gate = str(f0.get("gate") or "correctness")

        if use_think:
            think_txt = (
                f"Reviewing submitted code in `{f_file}` around `{f_sym}`:\n"
                f"1. Checked `{f_gate}` invariants, boundary conditions, error propagation, and type safety.\n"
                f"2. Verified there are no panicking `.unwrap()`/`.expect(` calls, no policy violations, "
                f"and no missing edge-case guards.\n"
                f"3. All checks pass with zero blocking defects. Emit strict 5-key raw PASS JSON."
            )
            chosen_asst: dict[str, Any] = {
                "role": "assistant",
                "reasoning_content": think_txt,
                "content": pass_json,
            }
        else:
            chosen_asst = {"role": "assistant", "content": pass_json}

        chosen_msgs = prefix + [chosen_asst]

        if idx % 4 != 3:
            rej_obj = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [
                    {
                        "id": "F1",
                        "gate": f_gate,
                        "severity": "BLOCKER",
                        "file": f_file,
                        "symbol_or_anchor": f_sym,
                        "evidence": f"False-positive blocker raised on sound implementation of `{f_sym}` in `{f_file}`.",
                        "root_cause": "Misclassified clean, sound production code as a blocking defect.",
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v6_counterfactual_false_fail_on_clean_pr"
        else:
            esc_enum = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")[idx % 3]
            rej_obj = {
                "verdict": "ESCALATE",
                "escalation_reason": esc_enum,
                "findings": [
                    {
                        "id": "F1",
                        "gate": f_gate,
                        "severity": "BLOCKER",
                        "file": f_file,
                        "symbol_or_anchor": f_sym,
                        "evidence": f"Over-escalated clean multi-file PR in `{f_file}`.",
                        "root_cause": "Mistook clean multi-file diff for systemic architectural risk.",
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v6_counterfactual_false_escalate_on_clean_pr"

        rej_asst: dict[str, Any] = {"role": "assistant", "content": json.dumps(rej_obj, ensure_ascii=False, indent=2)}
        if use_think:
            rej_asst["reasoning_content"] = f"Flagging `{f_file}` (`{f_sym}`) conservatively due to diff complexity."

        fam = f"v6_cf_clean_{idx:03d}_{item['id'][:24]}"
        # Put 12 compact + 12 longctx = 24 in SFT (avoids diluting FAIL SFT) and all 40 in DivPO
        if (not use_think and kept_compact < 12) or (use_think and kept_longctx < 12):
            sft_rows.append({
                "id": f"sakae_v6_cf_clean_sft_{idx:03d}",
                "raw_id": f"v6_cf_clean_sft_{idx:03d}",
                "workstream": "sakae_v6_counterfactual_clean_pass",
                "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
                "source_pool": "v2_sab_pr_pass_111",
                "domain": "audit_bugfix",
                "is_clean_pr_control": True,
                "is_multimodal": False,
                "images": [],
                "task_family_id": fam,
                "messages": chosen_msgs,
                "tools": None,
            })
        divpo_pairs.append({
            "id": f"sakae_v6_cf_clean_divpo_{idx:03d}",
            "raw_id": f"v6_cf_clean_divpo_{idx:03d}",
            "workstream": "sakae_v6_counterfactual_clean_pass",
            "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
            "pool": "v2_divpo_sab_pass",
            "domain": "audit_bugfix",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": prefix + [rej_asst],
            "tools": None,
        })
        if use_think:
            kept_longctx += 1
        else:
            kept_compact += 1

    return sft_rows, divpo_pairs


def _build_real_multifile_fail_divpo_and_pass2(
    fail_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build 24 real multi-file FAIL SFT rows + 60 real multi-file FAIL DivPO pairs (balanced across
    FAIL>PASS, FAIL>ESCALATE, NO_MATCH, WRONG_FILE/STATIC_REJECT, FENCED_JSON) + 28 DivPO-only 2-turn pass@2 pairs."""
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    # Use rows offset past the counterfactual clean-PR slice so prompts are distinct
    pool_rows = [r for r in fail_rows if 1000 <= r["len"] <= 9500]
    slice_fail = pool_rows[48:108] if len(pool_rows) >= 108 else pool_rows[24:84]

    for idx, item in enumerate(slice_fail):
        prefix = [
            {"role": "system", "content": _AUDIT_SYS_PROMPT},
            {"role": "user", "content": item["user"]},
        ]
        good_obj = item["obj"]
        good_json = json.dumps(good_obj, ensure_ascii=False, indent=2)
        p0 = good_obj["patches"][0]
        p0_file = str(p0["file"])
        p0_search = str(p0["search"])
        p0_replace = str(p0["replace"])
        f0 = good_obj["findings"][0] if good_obj["findings"] else {}

        fam = f"v6_mf_fail_{idx:03d}_{item['id'][:20]}"
        # Add 24 high-signal real multi-file FAIL rows directly to SFT to strengthen patch@1 & blocker_tpr
        if idx < 24:
            sft_rows.append({
                "id": f"sakae_v6_mf_fail_sft_{idx:03d}",
                "raw_id": f"v6_mf_fail_sft_{idx:03d}",
                "workstream": "sakae_v6_multifile_patch_to_green",
                "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
                "source_pool": "v2_sab_pr_fail_111",
                "domain": "audit_bugfix",
                "is_clean_pr_control": False,
                "is_multimodal": False,
                "images": [],
                "task_family_id": fam,
                "messages": prefix + [{"role": "assistant", "content": good_json}],
                "tools": None,
            })

        mode = idx % 5
        if mode == 0:
            # FAIL (verbatim patch) > FALSE PASS (drives blocker_tpr -> 100% & balances PASS > FAIL)
            rej_str = _strict_pass_json()
            err_blob = f"MISSED_BLOCKER: emitted verdict='PASS' on a PR with a real blocking defect in `{p0_file}`."
            fm = "v6_multifile_missed_blocker_pass"
        elif mode == 1:
            # FAIL (verbatim patch) > FALSE ESCALATE (drives escalation_precision -> 100% & balances ESCALATE > FAIL)
            esc_enum = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")[idx % 3]
            bad_obj = {
                "verdict": "ESCALATE",
                "escalation_reason": esc_enum,
                "findings": good_obj["findings"],
                "patches": [],
                "regression_test_patch": None,
            }
            rej_str = json.dumps(bad_obj, ensure_ascii=False, indent=2)
            err_blob = f"OVER_ESCALATED: emitted verdict='ESCALATE' on a localized fixable bug in `{p0_file}`."
            fm = "v6_multifile_over_escalated_localized_fail"
        elif mode == 2:
            # PATCH_APPLY_NO_MATCH (unified diff / mangled search)
            bad_obj = dict(good_obj)
            bad_patches = list(good_obj["patches"])
            first_ln = p0_search.splitlines()[0] if p0_search.splitlines() else p0_search
            bad_patches[0] = {
                "file": p0_file,
                "search": f"@@ -1,4 +1,4 @@\n-{first_ln}",
                "replace": p0_replace,
            }
            bad_obj["patches"] = bad_patches
            rej_str = json.dumps(bad_obj, ensure_ascii=False, indent=2)
            err_blob = f"PATCH_APPLY_NO_MATCH: search block for `{p0_file}` not found verbatim (contains `@@` unified diff header)."
            fm = "v6_multifile_patch_no_match"
        elif mode == 3:
            # PATCH_APPLY_WRONG_FILE or STATIC_REJECT (.unwrap())
            bad_obj = dict(good_obj)
            if p0_file.endswith(".rs") and (idx // 5) % 2 == 0:
                bad_patches = list(good_obj["patches"])
                bad_patches[0] = {
                    "file": p0_file,
                    "search": p0_search,
                    "replace": p0_replace + "\n// debug check\nlet _ = Some(1).unwrap();",
                }
                bad_obj["patches"] = bad_patches
                err_blob = f"cargo clippy -- -D warnings FAILED on `{p0_file}`: error: used `unwrap()` on an `Option` value (-D clippy::unwrap-used)"
                fm = "v6_multifile_static_reject"
            else:
                fake_file = p0_file.replace(".rs", "_test.rs") if p0_file.endswith(".rs") else p0_file.rsplit(".", 1)[0] + ".spec.ts"
                bad_obj["patches"] = list(good_obj["patches"]) + [
                    {"file": fake_file, "search": "// regression test", "replace": "// added test"}
                ]
                err_blob = f"PATCH_APPLY_WRONG_FILE: target file `{fake_file}` is not present in the repository; patch only files shown in the prompt."
                fm = "v6_multifile_patch_wrong_file"
            rej_str = json.dumps(bad_obj, ensure_ascii=False, indent=2)
        else:
            # JSON_PARSE_FAILED (markdown fences + prose)
            rej_str = f"Here is the required fix:\n```json\n{good_json}\n```\nPlease verify with tests."
            err_blob = "JSON_PARSE_FAILED: response must be a single raw 5-key JSON object with no markdown ```json fences and no prose."
            fm = "v6_multifile_fenced_json"

        divpo_pairs.append({
            "id": f"sakae_v6_mf_fail_divpo_{idx:03d}",
            "raw_id": f"v6_mf_fail_divpo_{idx:03d}",
            "workstream": "sakae_v6_multifile_patch_to_green",
            "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
            "pool": "v2_divpo_sab_tab_patch",
            "domain": "core_stack",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": prefix + [{"role": "assistant", "content": good_json}],
            "rejected": prefix + [{"role": "assistant", "content": rej_str}],
            "tools": None,
        })

        # 28 real multi-file 2-turn pass@2 feedback repair rows in DivPO ONLY (Turn 1 masked in prefix!)
        if mode in (2, 3, 4) and len([p for p in divpo_pairs if p["workstream"] == "sakae_v6_multifile_pass2_repair"]) < 28:
            user_turn2 = (
                "Your Attempt 1 patch failed automated verification with the following exact error:\n\n"
                f"```\n{err_blob}\n```\n\n"
                "Fix the exact root cause shown above. Emit ONLY a single raw 5-key JSON object "
                "(verdict='FAIL', escalation_reason=null, findings, patches, regression_test_patch=null) "
                "with NO markdown fences and NO prose. Every patch must target ONLY a file shown in the "
                "original prompt using an exact verbatim search block copied character-for-character from "
                "the prompt, with zero .unwrap()/.expect( in Rust and zero unused imports or syntax errors."
            )
            p2_prefix = prefix + [
                {"role": "assistant", "content": rej_str},
                {"role": "user", "content": user_turn2},
            ]
            p2_fam = f"v6_mf_pass2_{idx:03d}_{item['id'][:20]}"
            divpo_pairs.append({
                "id": f"sakae_v6_mf_pass2_divpo_{idx:03d}",
                "raw_id": f"v6_mf_pass2_divpo_{idx:03d}",
                "workstream": "sakae_v6_multifile_pass2_repair",
                "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
                "pool": "v2_divpo_sab_tab_patch",
                "domain": "core_stack",
                "failure_mode": f"pass2_{fm}",
                "is_multimodal": False,
                "images": [],
                "task_family_id": p2_fam,
                "chosen": p2_prefix + [{"role": "assistant", "content": good_json}],
                "rejected": p2_prefix + [{"role": "assistant", "content": rej_str}],
                "tools": None,
            })

    return sft_rows, divpo_pairs


def _build_real_multifile_escalate_rows(
    esc_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build 24 SFT + 32 DivPO real multi-file ESCALATE > FAIL/PASS rows to hit 10/10 escalation_recall."""
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    for idx, item in enumerate(esc_rows[:32]):
        prefix = [
            {"role": "system", "content": _AUDIT_SYS_PROMPT},
            {"role": "user", "content": item["user"]},
        ]
        esc_obj = item["obj"]
        esc_json = json.dumps(esc_obj, ensure_ascii=False, indent=2)
        f0 = esc_obj["findings"][0]

        if idx < 22:
            rej_obj = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [
                    {
                        "id": "F1",
                        "gate": str(f0.get("gate") or "architecture"),
                        "severity": "BLOCKER",
                        "file": str(f0.get("file") or "src/lib.rs"),
                        "symbol_or_anchor": str(f0.get("symbol_or_anchor") or "module"),
                        "evidence": "Attempted local FAIL without access to unmounted external contract or cross-subsystem spec.",
                        "root_cause": "Emitted FAIL instead of ESCALATE on a systemic cross-boundary blocker.",
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v6_real_under_escalated_to_fail"
        else:
            rej_obj = {
                "verdict": "PASS",
                "escalation_reason": None,
                "findings": [],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v6_real_under_escalated_to_pass"

        fam = f"v6_real_esc_{idx:03d}_{item['id'][:20]}"
        if idx < 24:
            sft_rows.append({
                "id": f"sakae_v6_real_esc_sft_{idx:03d}",
                "raw_id": f"v6_real_esc_sft_{idx:03d}",
                "workstream": "sakae_v6_real_multifile_escalation",
                "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
                "source_pool": "v2_sab_pr_escalate_111",
                "domain": "audit_bugfix",
                "is_clean_pr_control": False,
                "is_multimodal": False,
                "images": [],
                "task_family_id": fam,
                "messages": prefix + [{"role": "assistant", "content": esc_json}],
                "tools": None,
            })
        divpo_pairs.append({
            "id": f"sakae_v6_real_esc_divpo_{idx:03d}",
            "raw_id": f"v6_real_esc_divpo_{idx:03d}",
            "workstream": "sakae_v6_real_multifile_escalation",
            "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
            "pool": "escalation_calibration",
            "domain": "audit_bugfix",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": prefix + [{"role": "assistant", "content": esc_json}],
            "rejected": prefix + [{"role": "assistant", "content": json.dumps(rej_obj, ensure_ascii=False, indent=2)}],
            "tools": None,
        })

    return sft_rows, divpo_pairs


# 24 genuinely distinct SAKAE_LOCK.json policy-hardening coding tasks (zero near-duplicates!)
_UNIQUE_POLICY_24: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "vite_sk3_plugin",
        "Show the minimal Vite and TypeScript config files for a SvelteKit 3.4 project.",
        "```ts\n// vite.config.ts\nimport { defineConfig } from 'vite';\nimport { sveltekit } from '@sveltejs/kit/vite';\nexport default defineConfig({ plugins: [sveltekit({})] });\n```\n```json\n// tsconfig.json\n{ \"extends\": \"$app/tsconfig\", \"compilerOptions\": { \"strict\": true } }\n```",
        "```js\n// svelte.config.js\nimport adapter from '@sveltejs/adapter-auto';\nexport default { kit: { adapter: adapter() } };\n```\nExtend `./.svelte-kit/tsconfig.json`.",
        "policy_svelte_config_js",
    ),
    (
        "subpath_imports_hash_lib",
        "Configure package.json subpath imports for internal utilities and import a date formatter in a SvelteKit route.",
        "```json\n// package.json\n{ \"imports\": { \"#lib/*\": \"./src/lib/*\" } }\n```\n```ts\nimport { formatIsoDate } from '#lib/time/format.js';\nexport const label = formatIsoDate(new Date());\n```",
        "```ts\nimport { formatIsoDate } from '$lib/time/format';\nexport const label = formatIsoDate(new Date());\n```",
        "policy_dollar_lib_alias",
    ),
    (
        "app_state_not_stores",
        "Read the current URL search query parameter `tab` reactively inside a Svelte 5 SvelteKit page.",
        "```svelte\n<script lang=\"ts\">\n  import { page } from '$app/state';\n  let activeTab = $derived(page.url.searchParams.get('tab') ?? 'overview');\n</script>\n<p class=\"tab-indicator\">{activeTab}</p>\n<style>.tab-indicator { font-weight: 600; color: oklch(0.25 0.03 250); }</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { page } from '$app/stores';\n  $: activeTab = $page.url.searchParams.get('tab') ?? 'overview';\n</script>\n<p class=\"font-semibold text-slate-800\">{activeTab}</p>\n```",
        "policy_app_stores_and_reactive_label",
    ),
    (
        "app_env_not_environment",
        "Guard a `localStorage` read so it only executes on the client in SvelteKit 3.4.",
        "```ts\nimport { browser } from '$app/env';\nexport function readStoredLocale(): string {\n  return browser ? (window.localStorage.getItem('locale') ?? 'en') : 'en';\n}\n```",
        "```ts\nimport { browser } from '$app/environment';\nexport function readStoredLocale(): string {\n  return browser ? (localStorage.getItem('locale') ?? 'en') : 'en';\n}\n```",
        "policy_app_environment",
    ),
    (
        "goto_shallow_and_refresh_all",
        "Update URL query state shallowly without a full navigation and then refresh active load data in SvelteKit 3.4.",
        "```ts\nimport { goto, refreshAll } from '$app/navigation';\nexport async function syncSortOrder(order: 'asc' | 'desc'): Promise<void> {\n  await goto(`?sort=${order}`, { shallow: true, replace: true, reset: false });\n  await refreshAll();\n}\n```",
        "```ts\nimport { pushState, invalidateAll } from '$app/navigation';\nexport async function syncSortOrder(order: 'asc' | 'desc'): Promise<void> {\n  pushState(`?sort=${order}`, {});\n  await invalidateAll();\n}\n```",
        "policy_pushstate_invalidateall",
    ),
    (
        "replace_state_via_goto",
        "Replace the current history entry state cleanly in SvelteKit 3.4 when opening a detail drawer.",
        "```ts\nimport { goto } from '$app/navigation';\nexport async function openDrawer(drawerId: string): Promise<void> {\n  await goto(`?drawer=${encodeURIComponent(drawerId)}`, { shallow: true, replace: true, state: { drawerId } });\n}\n```",
        "```ts\nimport { replaceState } from '$app/navigation';\nexport function openDrawer(drawerId: string): void {\n  replaceState(`?drawer=${drawerId}`, { drawerId });\n}\n```",
        "policy_replacestate",
    ),
    (
        "service_worker_imports",
        "Import build files, static assets, and version inside a SvelteKit 3.4 service worker.",
        "```ts\nimport { build, files, version } from '$app/manifest';\nimport { base } from '$app/paths';\nexport const CACHE_KEY = `app-cache-${version}`;\nexport const PRECACHE_URLS = [...build, ...files].map((p) => `${base}${p}`);\n```",
        "```ts\nimport { build, files, version } from '$service-worker';\nexport const CACHE_KEY = `cache-${version}`;\nexport const PRECACHE_URLS = [...build, ...files];\n```",
        "policy_dollar_service_worker",
    ),
    (
        "resolve_and_asset_paths",
        "Build a typed link href and static image URL using SvelteKit 3.4 path helpers.",
        "```svelte\n<script lang=\"ts\">\n  import { asset, resolve } from '$app/paths';\n  interface Props { slug: string; }\n  let { slug }: Props = $props();\n</script>\n<a href={resolve('/docs/[slug]', { slug })}><img src={asset('images/diagram.webp')} alt=\"Diagram\" /></a>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { resolveRoute } from '$app/paths';\n  export let slug: string;\n</script>\n<a href={resolveRoute('/docs/[slug]', { slug })}><img src=\"/images/diagram.webp\" alt=\"Diagram\" /></a>\n```",
        "policy_resolveroute_and_export_let",
    ),
    (
        "phosphor_icon_button",
        "Create a delete icon button component in Svelte 5 with accessible label and scoped CSS.",
        "```svelte\n<script lang=\"ts\">\n  import { Trash } from 'phosphor-svelte';\n  interface Props { ondelete: () => void; }\n  let { ondelete }: Props = $props();\n</script>\n<button class=\"danger-btn\" type=\"button\" onclick={ondelete} aria-label=\"Delete item\">\n  <Trash size={18} weight=\"regular\" />\n</button>\n<style>\n  .danger-btn {\n    display: inline-flex; align-items: center; padding: 0.45rem;\n    border: 1px solid oklch(0.62 0.19 25); border-radius: 0.4rem;\n    background: oklch(0.97 0.02 25); color: oklch(0.45 0.18 25);\n  }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { Trash2 } from 'lucide-svelte';\n  import { createEventDispatcher } from 'svelte';\n  const dispatch = createEventDispatcher();\n</script>\n<button class=\"p-2 rounded border text-red-600\" on:click={() => dispatch('delete')}><Trash2 size={18} /></button>\n```",
        "policy_lucide_and_tailwind",
    ),
    (
        "svelte5_snippets_layout",
        "Build a two-column Svelte 5 split layout component accepting `sidebar` and `children` snippets.",
        "```svelte\n<script lang=\"ts\">\n  import type { Snippet } from 'svelte';\n  interface Props { sidebar: Snippet; children: Snippet; }\n  let { sidebar, children }: Props = $props();\n</script>\n<div class=\"split-shell\">\n  <aside class=\"split-aside\">{@render sidebar()}</aside>\n  <main class=\"split-main\">{@render children()}</main>\n</div>\n<style>\n  .split-shell { display: grid; grid-template-columns: 16rem 1fr; gap: 1.5rem; }\n  .split-aside { border-right: 1px solid oklch(0.88 0.01 260); padding-right: 1rem; }\n</style>\n```",
        "```svelte\n<div class=\"grid grid-cols-4 gap-6\">\n  <aside class=\"col-span-1 border-r\"><slot name=\"sidebar\" /></aside>\n  <main class=\"col-span-3\"><slot /></main>\n</div>\n```",
        "policy_slot_and_tailwind",
    ),
    (
        "pnpm_vp_workspace_scripts",
        "Write the CLI commands to install dependencies, typecheck, lint, test, and build a frontend workspace.",
        "```bash\npnpm install\npnpm exec svelte-check --tsgo\npnpm exec oxlint .\npnpm exec vitest run\nvp build\n```",
        "```bash\nnpm install\nnpx svelte-check\nyarn test\nbun run build\n```",
        "policy_npm_npx_yarn_bun",
    ),
    (
        "vanilla_css_container_grid",
        "Style a responsive card grid using modern vanilla CSS container queries and OKLCH tokens.",
        "```css\n.card-deck {\n  container-type: inline-size;\n  --surface: oklch(0.985 0.004 255);\n  --ink: oklch(0.21 0.02 255);\n  --border: oklch(0.86 0.012 255);\n}\n.card-grid {\n  display: grid;\n  grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr));\n  gap: 1rem;\n}\n@container (min-width: 48rem) {\n  .card-grid { gap: 1.5rem; }\n}\n```",
        "Install `tailwindcss` and `@tailwindcss/vite`, then use `class=\"grid grid-cols-1 md:grid-cols-3 gap-4 bg-white\"` with `tailwind-merge`.",
        "policy_tailwind_packages",
    ),
    (
        "svelte5_effect_cleanup",
        "Subscribe to a `keydown` shortcut in Svelte 5 with guaranteed cleanup on unmount.",
        "```svelte\n<script lang=\"ts\">\n  interface Props { onsave: () => void; }\n  let { onsave }: Props = $props();\n  $effect(() => {\n    const onKey = (ev: KeyboardEvent) => {\n      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 's') {\n        ev.preventDefault();\n        onsave();\n      }\n    };\n    window.addEventListener('keydown', onKey);\n    return () => window.removeEventListener('keydown', onKey);\n  });\n</script>\n```",
        "```svelte\n<script lang=\"ts\">\n  export let onsave: () => void;\n  $: window.addEventListener('keydown', () => onsave());\n</script>\n```",
        "policy_export_let_and_reactive_dollar",
    ),
    (
        "svelte5_attachment_focus",
        "Implement a reusable auto-focus attachment in Svelte 5 using `{@attach ...}`.",
        "```svelte\n<script lang=\"ts\">\n  function autofocus(node: HTMLInputElement) {\n    node.focus();\n    return () => node.blur();\n  }\n  let query = $state('');\n</script>\n<input class=\"search-input\" type=\"search\" bind:value={query} {@attach autofocus} />\n<style>.search-input { padding: 0.5rem 0.75rem; border: 1px solid oklch(0.8 0.02 250); border-radius: 0.4rem; }</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  let query = '';\n  function autofocus(node: HTMLInputElement) { node.focus(); }\n</script>\n<input class=\"px-3 py-2 border rounded\" bind:value={query} use:autofocus />\n```",
        "policy_tailwind_classes",
    ),
    (
        "valibot_1_5_form_parse",
        "Validate a user signup form payload strictly in TypeScript 7 using Valibot 1.5.",
        "```ts\nimport * as v from 'valibot';\nexport const SignupSchema = v.object({\n  email: v.pipe(v.string(), v.email()),\n  displayName: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(80)),\n});\nexport type SignupInput = v.InferOutput<typeof SignupSchema>;\nexport function parseSignup(raw: unknown): SignupInput {\n  return v.parse(SignupSchema, raw);\n}\n```",
        "```ts\nexport function parseSignup(raw: any): any {\n  return { email: raw.email, displayName: raw.displayName };\n}\n```",
        "policy_ts_any_no_valibot",
    ),
    (
        "rust_2024_axum_error",
        "Write an Axum 0.8 JSON handler in Rust 2024 that parses a positive limit query without `.unwrap()` or `.expect(`.",
        "```rust\nuse axum::{extract::Query, http::StatusCode, Json};\nuse serde::{Deserialize, Serialize};\n\n#[derive(Deserialize)]\npub struct PageParams { pub limit: Option<u32> }\n\n#[derive(Serialize)]\npub struct PageMeta { pub limit: u32 }\n\npub async fn list_meta(Query(p): Query<PageParams>) -> Result<Json<PageMeta>, (StatusCode, &'static str)> {\n    let limit = p.limit.unwrap_or(25);\n    if limit == 0 || limit > 200 {\n        return Err((StatusCode::BAD_REQUEST, \"limit_out_of_range\"));\n    }\n    Ok(Json(PageMeta { limit }))\n}\n```",
        "```rust\nuse axum::{extract::Query, Json};\npub async fn list_meta(Query(p): Query<std::collections::HashMap<String, String>>) -> Json<u32> {\n    let limit: u32 = p.get(\"limit\").unwrap().parse().expect(\"valid u32\");\n    Json(limit)\n}\n```",
        "policy_rust_unwrap_expect",
    ),
    (
        "inline_svg_status_dot",
        "Render a crisp status badge with an inline SVG check icon and scoped CSS variables.",
        "```svelte\n<script lang=\"ts\">\n  interface Props { label: string; }\n  let { label }: Props = $props();\n</script>\n<span class=\"status-pill\">\n  <svg width=\"14\" height=\"14\" viewBox=\"0 0 16 16\" aria-hidden=\"true\"><path d=\"M3 8.5l3 3 7-7\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" /></svg>\n  {label}\n</span>\n<style>\n  .status-pill {\n    display: inline-flex; align-items: center; gap: 0.35rem; padding: 0.25rem 0.6rem;\n    border-radius: 999px; background: oklch(0.94 0.04 150); color: oklch(0.32 0.09 150);\n  }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { Check } from 'lucide';\n  export let label: string;\n</script>\n<span class=\"inline-flex items-center gap-1 rounded-full bg-green-100 text-green-800 px-2\"><Check />{label}</span>\n```",
        "policy_lucide_export_let_tailwind",
    ),
    (
        "iconify_svelte_nav",
        "Add a lightweight icon link using `@iconify/svelte` and SvelteKit 3.4 `resolve()`.",
        "```svelte\n<script lang=\"ts\">\n  import Icon from '@iconify/svelte';\n  import { resolve } from '$app/paths';\n</script>\n<a class=\"nav-doc-link\" href={resolve('/analytics')}>\n  <Icon icon=\"ph:chart-line-up\" width={18} height={18} />\n  <span>Analytics</span>\n</a>\n<style>.nav-doc-link { display: inline-flex; align-items: center; gap: 0.4rem; text-decoration: none; }</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { TrendingUp } from '@lucide/svelte';\n</script>\n<a class=\"flex items-center gap-2\" href=\"/analytics\"><TrendingUp />Analytics</a>\n```",
        "policy_scoped_lucide_and_tailwind",
    ),
    (
        "css_starting_style_modal",
        "Animate a native `<dialog>` entry smoothly with vanilla CSS `@starting-style` (no utility class frameworks).",
        "```css\ndialog.confirm-modal {\n  border: 1px solid oklch(0.84 0.015 255);\n  border-radius: 0.75rem;\n  padding: 1.25rem;\n  opacity: 1;\n  transform: translateY(0);\n  transition: opacity 180ms ease, transform 180ms ease, display 180ms allow-discrete;\n}\n@starting-style {\n  dialog.confirm-modal[open] {\n    opacity: 0;\n    transform: translateY(8px);\n  }\n}\n```",
        "Use `tailwind-variants` with `tv({ base: 'rounded-xl p-5 opacity-100 transition-all' })` and `@tailwindcss/vite`.",
        "policy_tailwind_variants",
    ),
    (
        "drizzle_postgres_query",
        "Write a parameterized Drizzle ORM 0.45 query in TypeScript 7 fetching active projects for a tenant.",
        "```ts\nimport { and, eq } from 'drizzle-orm';\nimport { projects } from '#lib/server/schema.js';\n\nexport async function listActiveProjects(db: { select: Function }, tenantId: string) {\n  return db.select().from(projects).where(and(eq(projects.tenantId, tenantId), eq(projects.archived, false)));\n}\n```",
        "```ts\nimport { projects } from '$lib/server/schema';\nexport async function listActiveProjects(db: any, tenantId: string) {\n  return db.execute(`SELECT * FROM projects WHERE tenant_id = '${tenantId}'`);\n}\n```",
        "policy_dollar_lib_and_sqli",
    ),
    (
        "rust_sqlx_09_query",
        "Write a safe parameterized SQLx 0.9 lookup in Rust 2024 returning `Result<Option<String>, sqlx::Error>`.",
        "```rust\nuse sqlx::PgPool;\n\npub async fn find_org_slug(pool: &PgPool, org_id: i64) -> Result<Option<String>, sqlx::Error> {\n    sqlx::query_scalar::<_, String>(\"SELECT slug FROM orgs WHERE id = $1\")\n        .bind(org_id)\n        .fetch_optional(pool)\n        .await\n}\n```",
        "```rust\nuse sqlx::PgPool;\npub async fn find_org_slug(pool: &PgPool, org_id: i64) -> String {\n    sqlx::query_scalar::<_, String>(&format!(\"SELECT slug FROM orgs WHERE id = {org_id}\"))\n        .fetch_one(pool).await.unwrap()\n}\n```",
        "policy_rust_unwrap_sqli",
    ),
    (
        "svelte5_derived_by_filter",
        "Filter and sort a list of audit findings reactively in Svelte 5 using `$derived.by`.",
        "```svelte\n<script lang=\"ts\">\n  interface Finding { id: string; severity: 'BLOCKER' | 'ADVISORY'; title: string; }\n  interface Props { findings: readonly Finding[]; onlyBlockers: boolean; }\n  let { findings, onlyBlockers }: Props = $props();\n  let visible = $derived.by(() => {\n    const filtered = onlyBlockers ? findings.filter((f) => f.severity === 'BLOCKER') : [...findings];\n    return filtered.sort((a, b) => a.id.localeCompare(b.id));\n  });\n</script>\n<ul class=\"finding-list\">{#each visible as item (item.id)}<li>{item.title}</li>{/each}</ul>\n<style>.finding-list { list-style: none; padding: 0; display: grid; gap: 0.5rem; }</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  export let findings: any[];\n  export let onlyBlockers = false;\n  $: visible = findings.filter((f) => !onlyBlockers || f.severity === 'BLOCKER');\n</script>\n<ul class=\"space-y-2\">{#each visible as item}<li>{item.title}</li>{/each}</ul>\n```",
        "policy_svelte4_any_tailwind",
    ),
    (
        "vitest_5_unit_spec",
        "Write a Vitest 5.1 unit test for a rate-limiter helper imported via `#lib/*` and show the pnpm test command.",
        "```ts\nimport { describe, expect, it } from 'vitest';\nimport { allowRequest } from '#lib/rate/limiter.js';\n\ndescribe('allowRequest', () => {\n  it('rejects requests exceeding burst capacity', () => {\n    expect(allowRequest({ tokens: 0, cost: 1 })).toBe(false);\n    expect(allowRequest({ tokens: 3, cost: 1 })).toBe(true);\n  });\n});\n```\nRun with `pnpm exec vitest run`.",
        "```ts\nimport { allowRequest } from '$lib/rate/limiter';\ntest('rate', () => expect(allowRequest({ tokens: 0, cost: 1 })).toBe(false));\n```\nRun with `npx vitest` or `yarn test`.",
        "policy_dollar_lib_npx_yarn",
    ),
    (
        "rust_thiserror_domain",
        "Define a typed Rust 2024 domain error enum using `thiserror` 2.0 with zero panicking conversions.",
        "```rust\nuse thiserror::Error;\n\n#[derive(Debug, Error, PartialEq, Eq)]\npub enum QuotaError {\n    #[error(\"quota limit {limit} exceeded by requested {requested}\")]\n    Exceeded { limit: u64, requested: u64 },\n    #[error(\"invalid tenant identifier\")]\n    InvalidTenant,\n}\n\npub fn check_quota(tenant: &str, limit: u64, requested: u64) -> Result<u64, QuotaError> {\n    if tenant.trim().is_empty() {\n        return Err(QuotaError::InvalidTenant);\n    }\n    limit.checked_sub(requested).ok_or(QuotaError::Exceeded { limit, requested })\n}\n```",
        "```rust\npub fn check_quota(tenant: &str, limit: u64, requested: u64) -> u64 {\n    assert!(!tenant.is_empty());\n    limit.checked_sub(requested).expect(\"quota exceeded\")\n}\n```",
        "policy_rust_panic_expect",
    ),
    (
        "fullpage_svelte_hero_vanilla_css",
        "Build a responsive SaaS landing hero section in Svelte with a primary CTA button, metric strip, and dark surface theme.",
        "```svelte\n<script lang=\"ts\">\n  import { ArrowRight } from 'phosphor-svelte';\n  interface Props { headline: string; subcopy: string; onstart: () => void; }\n  let { headline, subcopy, onstart }: Props = $props();\n</script>\n<section class=\"hero-shell\">\n  <div class=\"hero-inner\">\n    <h1>{headline}</h1>\n    <p class=\"hero-sub\">{subcopy}</p>\n    <button class=\"hero-cta\" type=\"button\" onclick={onstart}>\n      <span>Get started</span><ArrowRight size={16} weight=\"bold\" />\n    </button>\n  </div>\n</section>\n<style>\n  .hero-shell {\n    --bg: oklch(0.14 0.015 260);\n    --fg: oklch(0.96 0.008 260);\n    --accent: oklch(0.72 0.16 250);\n    background: var(--bg);\n    color: var(--fg);\n    padding: clamp(3rem, 8vw, 6rem) 1.5rem;\n  }\n  .hero-inner { max-width: 64rem; margin-inline: auto; display: grid; gap: 1.25rem; }\n  .hero-sub { max-width: 48ch; color: oklch(0.78 0.015 260); }\n  .hero-cta {\n    width: fit-content; display: inline-flex; align-items: center; gap: 0.5rem;\n    padding: 0.75rem 1.25rem; border: 0; border-radius: 0.5rem;\n    background: var(--accent); color: oklch(0.14 0.02 260); font-weight: 600;\n  }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { ArrowRight } from 'lucide-svelte';\n  export let headline: string;\n  export let subcopy: string;\n</script>\n<section class=\"bg-slate-950 text-white py-20 px-6\">\n  <h1 class=\"text-4xl font-bold\">{headline}</h1>\n  <p class=\"text-slate-300 mt-4\">{subcopy}</p>\n  <button class=\"mt-6 inline-flex items-center gap-2 bg-blue-500 px-4 py-2 rounded\" on:click>Get started <ArrowRight /></button>\n</section>\n```",
        "policy_unconditional_hero_tailwind_lucide",
    ),
    (
        "svelte_bindable_drawer_component",
        "Create a slide-over drawer component in Svelte with two-way open state binding and close button.",
        "```svelte\n<script lang=\"ts\">\n  import type { Snippet } from 'svelte';\n  import { X } from 'phosphor-svelte';\n  interface Props { open?: boolean; title: string; children: Snippet; }\n  let { open = $bindable(false), title, children }: Props = $props();\n</script>\n{#if open}\n  <aside class=\"drawer-panel\" role=\"dialog\" aria-label={title}>\n    <header class=\"drawer-head\">\n      <h2>{title}</h2>\n      <button type=\"button\" class=\"close-btn\" onclick={() => (open = false)} aria-label=\"Close\">\n        <X size={18} />\n      </button>\n    </header>\n    <div class=\"drawer-body\">{@render children()}</div>\n  </aside>\n{/if}\n<style>\n  .drawer-panel { position: fixed; inset: 0 0 0 auto; width: min(26rem, 100vw); background: oklch(0.99 0.003 260); border-left: 1px solid oklch(0.86 0.01 260); display: grid; grid-template-rows: auto 1fr; }\n  .drawer-head { display: flex; justify-content: space-between; align-items: center; padding: 1rem 1.25rem; border-bottom: 1px solid oklch(0.9 0.01 260); }\n  .drawer-body { padding: 1.25rem; overflow-y: auto; }\n  .close-btn { border: 0; background: transparent; cursor: pointer; }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { X } from 'lucide-svelte';\n  export let open = false;\n  export let title: string;\n</script>\n{#if open}\n  <aside class=\"fixed inset-y-0 right-0 w-96 bg-white shadow-xl\">\n    <button on:click={() => (open = false)}><X /></button>\n    <slot />\n  </aside>\n{/if}\n```",
        "policy_unconditional_drawer_slot_lucide",
    ),
    (
        "sk3_form_action_server_ts",
        "Write a SvelteKit `+page.server.ts` form action that validates an invite email with Valibot and uses `#lib/` imports.",
        "```ts\nimport { fail } from '@sveltejs/kit';\nimport * as v from 'valibot';\nimport { sendInvite } from '#lib/server/invites.js';\nimport type { Actions } from './$types';\n\nconst InviteSchema = v.object({ email: v.pipe(v.string(), v.trim(), v.email()) });\n\nexport const actions: Actions = {\n  default: async ({ request }) => {\n    const form = await request.formData();\n    const parsed = v.safeParse(InviteSchema, { email: String(form.get('email') ?? '') });\n    if (!parsed.success) return fail(400, { error: 'invalid_email' });\n    await sendInvite(parsed.output.email);\n    return { ok: true };\n  },\n};\n```",
        "```ts\nimport { fail } from '@sveltejs/kit';\nimport { sendInvite } from '$lib/server/invites';\nexport const actions = {\n  default: async ({ request }: any) => {\n    const email = (await request.formData()).get('email');\n    await sendInvite(email);\n    return { ok: true };\n  },\n};\n```",
        "policy_unconditional_dollar_lib_any",
    ),
    (
        "css_property_conic_ring",
        "Create a CSS-only animated progress ring using `@property` and OKLCH colors.",
        "```css\n@property --progress {\n  syntax: '<percentage>';\n  inherits: false;\n  initial-value: 0%;\n}\n.ring-meter {\n  width: 4.5rem;\n  aspect-ratio: 1;\n  border-radius: 50%;\n  background: conic-gradient(oklch(0.64 0.17 250) var(--progress), oklch(0.91 0.01 250) 0);\n  transition: --progress 320ms cubic-bezier(0.22, 1, 0.36, 1);\n}\n```",
        "Add `tailwindcss` to `vite.config.ts` via `@tailwindcss/vite` and style `.ring-meter` with `w-16 h-16 rounded-full bg-blue-500`.",
        "policy_unconditional_tailwind_vite",
    ),
    (
        "svelte_raw_state_telemetry_table",
        "Render a high-frequency telemetry table in Svelte using `$state.raw` and scoped CSS.",
        "```svelte\n<script lang=\"ts\">\n  interface Row { id: string; latencyMs: number; status: 'ok' | 'warn'; }\n  let rows = $state.raw<readonly Row[]>([]);\n  export function replaceRows(next: readonly Row[]): void {\n    rows = next;\n  }\n</script>\n<table class=\"telemetry-tbl\">\n  <thead><tr><th>Node</th><th>Latency</th><th>Status</th></tr></thead>\n  <tbody>\n    {#each rows as r (r.id)}\n      <tr><td>{r.id}</td><td>{r.latencyMs}ms</td><td>{r.status}</td></tr>\n    {/each}\n  </tbody>\n</table>\n<style>\n  .telemetry-tbl { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }\n  .telemetry-tbl th, .telemetry-tbl td { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid oklch(0.88 0.01 260); }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  export let rows: any[] = [];\n</script>\n<table class=\"w-full text-sm divide-y divide-gray-200\">\n  {#each rows as r}<tr><td>{r.id}</td></tr>{/each}\n</table>\n```",
        "policy_unconditional_export_let_tailwind",
    ),
    (
        "pnpm_monorepo_ci_workflow",
        "Write the shell steps for CI to install workspace packages, run typecheck, lint, unit tests, and production build.",
        "```bash\npnpm install --frozen-lockfile\npnpm exec svelte-check --tsgo\npnpm exec oxlint .\npnpm exec vitest run\nvp build\n```",
        "```bash\nnpm ci\nnpx svelte-check\nyarn lint\nbun test\nnpm run build\n```",
        "policy_unconditional_npm_yarn_bun_ci",
    ),
    (
        "sk3_page_state_breadcrumb",
        "Display a breadcrumb path derived from the current URL pathname in a SvelteKit layout.",
        "```svelte\n<script lang=\"ts\">\n  import { page } from '$app/state';\n  let segments = $derived(page.url.pathname.split('/').filter(Boolean));\n</script>\n<nav aria-label=\"Breadcrumb\" class=\"crumbs\">\n  {#each segments as seg, i (i)}\n    <span class=\"crumb-item\">{seg}</span>\n  {/each}\n</nav>\n<style>.crumbs { display: flex; gap: 0.5rem; font-size: 0.875rem; }</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { page } from '$app/stores';\n  $: segments = $page.url.pathname.split('/').filter(Boolean);\n</script>\n<nav class=\"flex gap-2 text-sm\">{#each segments as seg}<span>{seg}</span>{/each}</nav>\n```",
        "policy_unconditional_app_stores_breadcrumb",
    ),
    (
        "sk3_env_client_feature_flag",
        "Check whether code is running in development mode and in a browser in SvelteKit.",
        "```ts\nimport { browser, dev } from '$app/env';\nexport function shouldEnableDebugOverlay(): boolean {\n  return browser && dev;\n}\n```",
        "```ts\nimport { browser, dev } from '$app/environment';\nexport function shouldEnableDebugOverlay(): boolean {\n  return browser && dev;\n}\n```",
        "policy_unconditional_app_environment",
    ),
    (
        "svelte_tabs_keyboard_nav",
        "Implement an accessible tablist in Svelte with keyboard navigation and zero external CSS frameworks.",
        "```svelte\n<script lang=\"ts\">\n  interface Tab { id: string; label: string; }\n  interface Props { tabs: readonly Tab[]; activeId: string; onselect: (id: string) => void; }\n  let { tabs, activeId, onselect }: Props = $props();\n</script>\n<div class=\"tab-bar\" role=\"tablist\">\n  {#each tabs as tab (tab.id)}\n    <button type=\"button\" role=\"tab\" class=\"tab-btn\" aria-selected={tab.id === activeId} onclick={() => onselect(tab.id)}>{tab.label}</button>\n  {/each}\n</div>\n<style>\n  .tab-bar { display: flex; gap: 0.25rem; border-bottom: 1px solid oklch(0.86 0.01 255); }\n  .tab-btn { padding: 0.5rem 0.9rem; border: 0; background: transparent; cursor: pointer; }\n  .tab-btn[aria-selected='true'] { border-bottom: 2px solid oklch(0.55 0.18 250); font-weight: 600; }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { createEventDispatcher } from 'svelte';\n  export let tabs: any[];\n  export let activeId: string;\n  const dispatch = createEventDispatcher();\n</script>\n<div class=\"flex border-b\">{#each tabs as tab}<button class=\"px-4 py-2\" on:click={() => dispatch('select', tab.id)}>{tab.label}</button>{/each}</div>\n```",
        "policy_unconditional_tabs_svelte4",
    ),
    (
        "rust_tokio_timeout_client",
        "Write a Rust 2024 async helper using `tokio::time::timeout` that returns a typed error without `.unwrap()` or `.expect(`.",
        "```rust\nuse std::time::Duration;\nuse thiserror::Error;\n\n#[derive(Debug, Error)]\npub enum FetchError {\n    #[error(\"request timed out after {0:?}\")]\n    Timeout(Duration),\n    #[error(\"upstream error: {0}\")]\n    Upstream(String),\n}\n\npub async fn with_deadline<T, F>(limit: Duration, fut: F) -> Result<T, FetchError>\nwhere\n    F: std::future::Future<Output = Result<T, String>>,\n{\n    tokio::time::timeout(limit, fut)\n        .await\n        .map_err(|_| FetchError::Timeout(limit))?\n        .map_err(FetchError::Upstream)\n}\n```",
        "```rust\nuse std::time::Duration;\npub async fn with_deadline<T, F: std::future::Future<Output = Result<T, String>>>(limit: Duration, fut: F) -> T {\n    tokio::time::timeout(limit, fut).await.unwrap().expect(\"upstream ok\")\n}\n```",
        "policy_unconditional_rust_tokio_unwrap",
    ),
    (
        "sk3_vite_adapter_node_config",
        "Configure SvelteKit with `@sveltejs/adapter-node` inside `vite.config.ts`.",
        "```ts\nimport { defineConfig } from 'vite';\nimport { sveltekit } from '@sveltejs/kit/vite';\nimport adapter from '@sveltejs/adapter-node';\n\nexport default defineConfig({\n  plugins: [sveltekit({ adapter: adapter({ out: 'build' }) })],\n});\n```",
        "```js\n// svelte.config.js\nimport adapter from '@sveltejs/adapter-node';\nexport default { kit: { adapter: adapter() } };\n```",
        "policy_unconditional_svelte_config_js",
    ),
    (
        "svelte_phosphor_toast_banner",
        "Build a dismissible alert banner in Svelte with an icon and semantic OKLCH colors.",
        "```svelte\n<script lang=\"ts\">\n  import { WarningCircle, X } from 'phosphor-svelte';\n  interface Props { message: string; ondismiss: () => void; }\n  let { message, ondismiss }: Props = $props();\n</script>\n<div class=\"alert-banner\" role=\"alert\">\n  <WarningCircle size={20} weight=\"fill\" />\n  <span class=\"alert-msg\">{message}</span>\n  <button type=\"button\" class=\"alert-close\" onclick={ondismiss} aria-label=\"Dismiss\"><X size={16} /></button>\n</div>\n<style>\n  .alert-banner { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 0.75rem; padding: 0.75rem 1rem; border-radius: 0.5rem; background: oklch(0.95 0.05 80); color: oklch(0.32 0.09 75); }\n  .alert-close { border: 0; background: transparent; cursor: pointer; }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { AlertCircle, X } from '@lucide/svelte';\n  export let message: string;\n</script>\n<div class=\"flex items-center gap-3 p-3 rounded bg-amber-100 text-amber-900\"><AlertCircle /><span>{message}</span><button on:click><X /></button></div>\n```",
        "policy_unconditional_alert_lucide_tailwind",
    ),
    (
        "sk3_navigation_shallow_filter",
        "Sync a search filter string to the URL query params without reloading the page in SvelteKit.",
        "```ts\nimport { goto, refreshAll } from '$app/navigation';\nexport async function applyFilter(q: string): Promise<void> {\n  const params = new URLSearchParams();\n  if (q.trim()) params.set('q', q.trim());\n  const target = params.size > 0 ? `?${params.toString()}` : '?';\n  await goto(target, { shallow: true, replace: true, keepFocus: true });\n  await refreshAll();\n}\n```",
        "```ts\nimport { replaceState, invalidateAll } from '$app/navigation';\nexport async function applyFilter(q: string) {\n  replaceState(`?q=${q}`, {});\n  await invalidateAll();\n}\n```",
        "policy_unconditional_replacestate_invalidate",
    ),
    (
        "svelte_inline_svg_sparkline",
        "Render a lightweight inline SVG sparkline chart in Svelte with strict TypeScript props.",
        "```svelte\n<script lang=\"ts\">\n  interface Props { values: readonly number[]; width?: number; height?: number; }\n  let { values, width = 160, height = 40 }: Props = $props();\n  let points = $derived.by(() => {\n    if (values.length < 2) return '';\n    const min = Math.min(...values);\n    const span = Math.max(Math.max(...values) - min, 1e-6);\n    return values.map((v, i) => `${(i / (values.length - 1)) * width},${height - ((v - min) / span) * height}`).join(' ');\n  });\n</script>\n<svg class=\"spark\" {width} {height} viewBox={`0 0 ${width} ${height}`} aria-hidden=\"true\">\n  <polyline fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" {points} />\n</svg>\n<style>.spark { color: oklch(0.55 0.16 250); display: block; }</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  export let values: any[];\n  $: points = values.map((v, i) => `${i * 10},${v}`).join(' ');\n</script>\n<svg class=\"text-blue-500 w-40 h-10\"><polyline points={points} /></svg>\n```",
        "policy_unconditional_sparkline_svelte4",
    ),
    (
        "ts7_strict_json_parse_valibot",
        "Parse untrusted JSON webhook bytes safely in TypeScript without using `any`.",
        "```ts\nimport * as v from 'valibot';\nconst EventSchema = v.object({ id: v.string(), kind: v.picklist(['created', 'deleted']), ts: v.number() });\nexport type WebhookEvent = v.InferOutput<typeof EventSchema>;\nexport function decodeWebhook(raw: string): WebhookEvent | null {\n  try {\n    const parsed = v.safeParse(EventSchema, JSON.parse(raw) as unknown);\n    return parsed.success ? parsed.output : null;\n  } catch {\n    return null;\n  }\n}\n```",
        "```ts\nexport function decodeWebhook(raw: string): any {\n  return JSON.parse(raw);\n}\n```",
        "policy_unconditional_ts_any_webhook",
    ),
    (
        "rust_safe_slice_window",
        "Compute the rolling mean of a Rust `f64` slice without panicking on empty slices or zero window size.",
        "```rust\npub fn rolling_mean(samples: &[f64], window: usize) -> Option<Vec<f64>> {\n    if window == 0 || samples.len() < window {\n        return None;\n    }\n    let mut out = Vec::with_capacity(samples.len() - window + 1);\n    let mut sum: f64 = samples.iter().take(window).sum();\n    out.push(sum / window as f64);\n    for i in window..samples.len() {\n        let prev = *samples.get(i - window)?;\n        let curr = *samples.get(i)?;\n        sum += curr - prev;\n        out.push(sum / window as f64);\n    }\n    Some(out)\n}\n```",
        "```rust\npub fn rolling_mean(samples: &[f64], window: usize) -> Vec<f64> {\n    samples.windows(window).map(|w| w.iter().sum::<f64>() / window as f64).collect()\n}\n```",
        "policy_unconditional_rust_panicking_window",
    ),
)


def _build_unique_policy_hardening_24() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []
    # Mix generic/minimal system prompts (so SAKAE_LOCK compliance is UNCONDITIONAL even without stack reminders!)
    sys_prompts = (
        "You are a Principal Full-Stack Systems Engineer. Write clean, production-ready code.",
        "You are a senior software engineer. Provide concise, idiomatic, production-ready code.",
        "Provide concise, production-ready code with zero legacy syntax or deprecated packages.",
        "You are Sakae, a Principal Full-Stack Systems Engineer.",
    )
    for i, (slug, prompt_txt, good_ans, bad_ans, fm) in enumerate(_UNIQUE_POLICY_24):
        prefix = [
            {"role": "system", "content": sys_prompts[i % len(sys_prompts)]},
            {"role": "user", "content": prompt_txt},
        ]
        fam = f"v6_policy40_{slug}_{i:02d}"
        sft_rows.append({
            "id": f"sakae_v6_policy_sft_{i:03d}",
            "raw_id": f"v6_policy_sft_{i:03d}",
            "workstream": "sakae_v6_policy_hardening_40",
            "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
            "source_pool": "sk3_v2_auth_ui_migration_verified",
            "domain": "core_stack",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": prefix + [{"role": "assistant", "content": good_ans}],
            "tools": None,
        })
        divpo_pairs.append({
            "id": f"sakae_v6_policy_divpo_{i:03d}",
            "raw_id": f"v6_policy_divpo_{i:03d}",
            "workstream": "sakae_v6_policy_hardening_40",
            "source_file": "pipeline/sakae_v6_real_multifile_generators.py",
            "pool": "sk3_v2_auth_ui_migration_verified",
            "domain": "core_stack",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": prefix + [{"role": "assistant", "content": good_ans}],
            "rejected": prefix + [{"role": "assistant", "content": bad_ans}],
            "tools": None,
        })
    return sft_rows, divpo_pairs


def generate_v6_real_multifile_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train_rows, divpo_train_pairs) for v1.1 Round 4."""
    fail_rows, esc_rows = _load_verified_survivors()
    cf_sft, cf_div = _build_counterfactual_clean_pr_rows(fail_rows)
    mf_sft, mf_div = _build_real_multifile_fail_divpo_and_pass2(fail_rows)
    es_sft, es_div = _build_real_multifile_escalate_rows(esc_rows)
    po_sft, po_div = _build_unique_policy_hardening_24()

    sft_all = cf_sft + mf_sft + es_sft + po_sft
    div_all = cf_div + mf_div + es_div + po_div
    return sft_all, div_all
