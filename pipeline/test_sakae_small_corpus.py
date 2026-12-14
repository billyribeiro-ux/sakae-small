"""Certification test suite for Sakae Small (9B) clean-slate corpus release_v1."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import pytest

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from build_sakae_small_v1 import (  # noqa: E402
    HARD_BANNED_LEGACY_SUBSTRINGS,
    LOCK_PATH,
    MAX_BLOCKED_RATE,
    MAX_NARRATED_STOP_RATE,
    MAX_SEQ_LEN,
    MIN_ASSISTANT_LOSS_TOKENS,
    MIN_SUPERVISED_RATIO,
    MIN_VALID_PAIRS_PER_POOL,
    QWEN_SNAPSHOT_DIR,
    SHORTCUT_CEILING,
    SHORTCUT_TARGET,
    PolicyScanner,
    QwenTokenizerAuditor,
    assert_not_banned_source,
    check_behavioral_row,
    decode_image_dimensions,
    extract_user_prompt,
    file_sha256,
    load_jsonl,
    normalize_text,
    validate_vlm_trajectory_and_images,
)

import os

RELEASE_DIR = Path(os.environ.get("SAKAE_RELEASE_DIR", "/Users/billyribeiro/sakae-small/data/release_v1"))


def test_required_deliverables_exist() -> None:
    required = [
        "sft_train.jsonl",
        "sft_valid.jsonl",
        "divpo_train.jsonl",
        "divpo_valid.jsonl",
        "RELEASE_MANIFEST.json",
        "LEAKAGE_AND_POLICY_REPORT.json",
        "SHORTCUT_AUDIT.json",
        "BEHAVIORAL_POISONING_REPORT.json",
        "QUARANTINE_SUMMARY.json",
        "CORPUS_V1_EVIDENCE.md",
    ]
    for name in required:
        p = RELEASE_DIR / name
        assert p.is_file(), f"Missing deliverable: {p}"
    assert (RELEASE_DIR / "quarantine").is_dir()


def test_manifest_and_sha256_integrity() -> None:
    manifest = json.loads((RELEASE_DIR / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "PASS"
    assert manifest["sakae_lock_sha256"] == file_sha256(LOCK_PATH)

    for fname, expected_sha in manifest["sha256"].items():
        actual_sha = hashlib.sha256((RELEASE_DIR / fname).read_bytes()).hexdigest()
        assert actual_sha == expected_sha, f"SHA mismatch on {fname}"

    # Verify zero hard-banned legacy sources
    raw_manifest = json.dumps(manifest).lower()
    for banned in HARD_BANNED_LEGACY_SUBSTRINGS:
        assert banned not in raw_manifest, f"Banned legacy source referenced: {banned}"


def test_counts_and_9b_domain_mix() -> None:
    manifest = json.loads((RELEASE_DIR / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
    counts = manifest["counts"]
    assert 1800 <= counts["sft_train"] <= 2400
    assert counts["sft_valid"] >= 200
    assert counts["divpo_train"] >= 600
    assert counts["divpo_valid"] >= 150

    pcts = manifest["sft_train_domain_percentages"]
    assert 40.0 <= pcts["audit_bugfix"] <= 45.0
    assert 35.0 <= pcts["core_stack"] <= 40.0
    assert 10.0 <= pcts["shipping_containers"] <= 15.0
    assert pcts["ui_motion_hygiene"] <= 5.0


def test_quarantine_accounting_invariant() -> None:
    qsum = json.loads((RELEASE_DIR / "QUARANTINE_SUMMARY.json").read_text(encoding="utf-8"))
    for split, ac in qsum["accounting"].items():
        assert ac["invariant_ok"] is True
        assert ac["admitted"] + ac["deduped"] + ac["quarantined"] == ac["total_ingested"]
        qfile = RELEASE_DIR / "quarantine" / f"{split}_quarantine.jsonl"
        assert qfile.is_file()
        q_lines = [l for l in qfile.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(q_lines) == ac["quarantined"]


def test_zero_policy_leaks_independent_rescan() -> None:
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    scanner = PolicyScanner(lock)

    for fname in ("sft_train.jsonl", "sft_valid.jsonl"):
        for row in load_jsonl(RELEASE_DIR / fname):
            leaks = scanner.scan_messages(row["messages"])
            assert not leaks, f"Policy leak in {fname} row {row['id']}: {leaks}"

    for fname in ("divpo_train.jsonl", "divpo_valid.jsonl"):
        for row in load_jsonl(RELEASE_DIR / fname):
            leaks = scanner.scan_messages(row["chosen"])
            assert not leaks, f"Policy leak in {fname} chosen row {row['id']}: {leaks}"


def test_behavioral_anti_poisoning_gate() -> None:
    report = json.loads((RELEASE_DIR / "BEHAVIORAL_POISONING_REPORT.json").read_text(encoding="utf-8"))
    assert report["status"] == "PASS"
    assert report["sft_train_blocked_rate"] <= MAX_BLOCKED_RATE
    assert report["sft_train_blocked_without_find_files"] == 0
    assert report["sft_train_narrated_zero_edit_rate"] <= MAX_NARRATED_STOP_RATE
    assert report["sft_train_hallucinated_paths_or_urls"] == 0
    assert report["divpo_directional_check_pass"] is True

    # Independent check on sft_train.jsonl
    rows = load_jsonl(RELEASE_DIR / "sft_train.jsonl")
    for row in rows:
        beh = check_behavioral_row(row["messages"])
        assert not beh["blocked_without_find"], f"Ungrounded BLOCKED in {row['id']}"
        assert not beh["has_hallucinated"], f"Hallucinated path/URL in {row['id']}"


def test_train_valid_anti_leakage_independent() -> None:
    report = json.loads((RELEASE_DIR / "LEAKAGE_AND_POLICY_REPORT.json").read_text(encoding="utf-8"))
    assert report["status"] == "PASS"
    assert report["policy_leaks_in_admitted_gold_and_chosen"] == 0
    assert report["train_valid_shared_task_family_ids"] == 0
    assert report["train_valid_shared_normalized_prompts"] == 0
    assert report["train_valid_code_clones_jaccard_ge_0_85"] == 0
    assert report["eval_holdout_leaks_in_admitted"] == 0

    sft_tr = load_jsonl(RELEASE_DIR / "sft_train.jsonl")
    sft_va = load_jsonl(RELEASE_DIR / "sft_valid.jsonl")
    div_tr = load_jsonl(RELEASE_DIR / "divpo_train.jsonl")
    div_va = load_jsonl(RELEASE_DIR / "divpo_valid.jsonl")

    tr_fams = {r["task_family_id"] for r in sft_tr} | {r["task_family_id"] for r in div_tr}
    va_fams = {r["task_family_id"] for r in sft_va} | {r["task_family_id"] for r in div_va}
    assert len(tr_fams & va_fams) == 0

    tr_prompts = {normalize_text(extract_user_prompt(r["messages"])) for r in sft_tr} | {
        normalize_text(extract_user_prompt(r["chosen"])) for r in div_tr
    }
    va_prompts = {normalize_text(extract_user_prompt(r["messages"])) for r in sft_va} | {
        normalize_text(extract_user_prompt(r["chosen"])) for r in div_va
    }
    tr_prompts.discard("")
    va_prompts.discard("")
    assert len(tr_prompts & va_prompts) == 0


def test_5axis_per_pool_shortcut_audit() -> None:
    audit = json.loads((RELEASE_DIR / "SHORTCUT_AUDIT.json").read_text(encoding="utf-8"))
    assert audit["status"] == "PASS"
    assert audit["enforced_pool_count"] >= 12
    assert audit["total_divpo_valid_pairs"] >= 300
    assert audit["failed_pools"] == []

    required_new_pools = {
        "escalation_calibration",
        "tool3_multistep_sequencing",
        "truth_thinking_discipline",
        "greenfield_multifile_completeness",
        "vlm_multimodal_audit",
    }
    assert required_new_pools.issubset(set(audit["pools"].keys())), (
        f"Missing required enforced pools: {required_new_pools - set(audit['pools'].keys())}"
    )

    for pool, info in audit["pools"].items():
        assert info["distinct_encoded_pairs"] >= MIN_VALID_PAIRS_PER_POOL, f"{pool} < 25 distinct pairs"
        assert info["post_tokenization_collapses"] == 0, f"{pool} has collapses"
        assert info["max_axis"] <= SHORTCUT_CEILING, f"{pool} exceeds hard ceiling 0.85"
        assert info["max_axis"] <= SHORTCUT_TARGET, f"{pool} exceeds target 0.75"


def test_targeted_upgrade_pool_and_greenfield_coverage() -> None:
    from collections import Counter

    sft_tr = load_jsonl(RELEASE_DIR / "sft_train.jsonl")
    sft_va = load_jsonl(RELEASE_DIR / "sft_valid.jsonl")
    div_tr = load_jsonl(RELEASE_DIR / "divpo_train.jsonl")
    div_va = load_jsonl(RELEASE_DIR / "divpo_valid.jsonl")

    sft_tr_pools = Counter(r["source_pool"] for r in sft_tr)
    sft_va_pools = Counter(r["source_pool"] for r in sft_va)
    div_tr_pools = Counter(r["pool"] for r in div_tr)
    div_va_pools = Counter(r["pool"] for r in div_va)

    for pool in ("escalation_calibration", "tool3_multistep_sequencing", "truth_thinking_discipline"):
        assert div_tr_pools[pool] >= 40, f"divpo_train {pool} < 40"
        assert div_va_pools[pool] >= 25, f"divpo_valid {pool} < 25"
        assert sft_tr_pools[pool] >= 30, f"sft_train {pool} < 30"
        assert sft_va_pools[pool] >= 12, f"sft_valid {pool} < 12"

    assert 100 <= sft_tr_pools["greenfield_multifile_build"] <= 150
    assert sft_va_pools["greenfield_multifile_build"] >= 15
    assert div_tr_pools["greenfield_multifile_completeness"] >= 40
    assert div_va_pools["greenfield_multifile_completeness"] >= 25
    assert div_va_pools["vlm_multimodal_audit"] >= 25


def test_real_tokenizer_budget_and_truncation_gate() -> None:
    manifest = json.loads((RELEASE_DIR / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
    tb = manifest["tokenizer_budget"]
    assert tb["max_seq_len"] == MAX_SEQ_LEN
    for key in (
        "sft_train",
        "sft_valid",
        "divpo_train_chosen",
        "divpo_train_rejected",
        "divpo_valid_chosen",
        "divpo_valid_rejected",
    ):
        stats = tb[key]
        assert stats["over_max_seq_len"] == 0, f"{key} has overlength rows"
        assert stats["zero_supervised_rows"] == 0, f"{key} has zero supervised rows"
        assert stats["sliced_mid_think"] == 0, f"{key} has mid-think slice"
        assert stats["sliced_mid_tool_call"] == 0, f"{key} has mid-tool slice"
        assert stats["dropped_im_end"] == 0, f"{key} dropped im_end"
        assert stats["assistant_loss_tokens_min"] >= MIN_ASSISTANT_LOSS_TOKENS
        assert stats["supervised_ratio_min"] >= MIN_SUPERVISED_RATIO


def test_policy_and_behavioral_unit_guards() -> None:
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    scanner = PolicyScanner(lock)

    assert "policy_tailwind_or_apply" in scanner.scan_messages(
        [{"role": "assistant", "content": "```css\n.btn { @apply px-4; }\n```"}]
    )
    assert "policy_lucide_package" in scanner.scan_messages(
        [{"role": "assistant", "content": "```ts\nimport { Home } from 'lucide-svelte';\n```"}]
    )
    assert "policy_forbidden_package_manager" in scanner.scan_messages(
        [{"role": "assistant", "content": "```bash\nnpm install svelte\n```"}]
    )
    assert "policy_svelte4_legacy_syntax" in scanner.scan_messages(
        [{"role": "assistant", "content": "```svelte\n<script>export let count = 0;</script>\n```"}]
    )
    assert "policy_sveltekit2_legacy_syntax" in scanner.scan_messages(
        [{"role": "assistant", "content": "```ts\nimport { page } from '$app/stores';\n```"}]
    )
    assert "policy_axum_legacy_route_syntax" in scanner.scan_messages(
        [{"role": "assistant", "content": '```rust\nRouter::new().route("/users/:id", get(h))\n```'}]
    )

    beh = check_behavioral_row([
        {"role": "assistant", "content": "BLOCKED (missing files) NEEDS_SOURCE_SNAPSHOTS"}
    ])
    assert beh["blocked_without_find"] is True

    beh_narr = check_behavioral_row([
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"type": "function", "function": {"name": "read_file", "arguments": {"path": "a.rs"}}}],
        },
        {"role": "assistant", "content": "Next action: I will now apply the patch to a.rs."},
    ])
    assert beh_narr["narrated_zero_edit"] is True

    with pytest.raises(RuntimeError):
        assert_not_banned_source(Path("/Users/billyribeiro/forge-9b-mighty/lanes/m4_surgical_truth/rows.jsonl"))
    with pytest.raises(RuntimeError):
        assert_not_banned_source(Path("/Users/billyribeiro/forge-9b-mighty/lanes/v2_0_teacher_distilled/rows.jsonl"))


def test_multimodal_vlm_integrity_and_image_masking() -> None:
    manifest = json.loads((RELEASE_DIR / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
    vlm = manifest["multimodal_vlm"]
    assert vlm["status"] == "PASS"
    assert vlm["image_token_id"] == 248056
    assert vlm["unmasked_image_tokens_248056"] == 0
    assert 8.0 <= vlm["sft_train_vlm_share_pct"] <= 12.0
    assert 8.0 <= vlm["divpo_train_vlm_share_pct"] <= 12.0
    assert vlm["sft_valid_vlm_rows"] >= 15
    assert vlm["divpo_valid_vlm_rows"] >= 25

    # Independently verify every VLM row on disk decodes cleanly and has zero train <-> valid image overlap
    train_imgs: set[str] = set()
    valid_imgs: set[str] = set()
    sample_vlm_sft = None
    sample_vlm_divpo = None
    sample_vlm_divpo_valid = None

    for fname, key, target_set in (
        ("sft_train.jsonl", "messages", train_imgs),
        ("sft_valid.jsonl", "messages", valid_imgs),
        ("divpo_train.jsonl", "chosen", train_imgs),
        ("divpo_valid.jsonl", "chosen", valid_imgs),
    ):
        for row in load_jsonl(RELEASE_DIR / fname):
            imgs = row.get("images") or []
            if not imgs:
                continue
            assert row.get("is_multimodal") is True
            reasons, vis_counts = validate_vlm_trajectory_and_images(row[key], imgs)
            assert not reasons, f"VLM format/image failure in {fname} row {row['id']}: {reasons}"
            assert len(vis_counts) == len(imgs)
            for ip in imgs:
                w, h = decode_image_dimensions(Path(ip))
                assert w > 0 and h > 0
                target_set.add(ip)
            if fname == "sft_train.jsonl" and sample_vlm_sft is None:
                sample_vlm_sft = row
            if fname == "divpo_train.jsonl" and sample_vlm_divpo is None:
                sample_vlm_divpo = row
            if fname == "divpo_valid.jsonl" and sample_vlm_divpo_valid is None:
                sample_vlm_divpo_valid = row

    assert len(train_imgs & valid_imgs) == 0, "Shared VLM image path across train <-> valid"
    assert sample_vlm_sft is not None and sample_vlm_divpo is not None and sample_vlm_divpo_valid is not None

    # Verify real Qwen3.5-9B tokenizer expansion + exact labels[input_ids == 248056] == -100 masking
    auditor = QwenTokenizerAuditor(QWEN_SNAPSHOT_DIR, image_token_id=248056)
    sft_res = auditor.render_and_audit(sample_vlm_sft["messages"], tools=sample_vlm_sft.get("tools"), images=sample_vlm_sft["images"])
    assert sft_res["is_multimodal"] is True
    assert sft_res["visual_tokens"] > 0
    assert sft_res["unmasked_image_tokens"] == 0
    assert not sft_res["reasons"]

    div_res = auditor.render_and_audit(sample_vlm_divpo["chosen"], tools=sample_vlm_divpo.get("tools"), images=sample_vlm_divpo["images"])
    assert div_res["is_multimodal"] is True
    assert div_res["visual_tokens"] > 0
    assert div_res["unmasked_image_tokens"] == 0
    assert not div_res["reasons"]

    div_va_res = auditor.render_and_audit(
        sample_vlm_divpo_valid["chosen"],
        tools=sample_vlm_divpo_valid.get("tools"),
        images=sample_vlm_divpo_valid["images"],
    )
    assert div_va_res["is_multimodal"] is True
    assert div_va_res["visual_tokens"] > 0
    assert div_va_res["unmasked_image_tokens"] == 0
    assert not div_va_res["reasons"]

    # Negative check: missing image fails closed
    bad_reasons, _ = validate_vlm_trajectory_and_images(
        [
            {"role": "user", "content": [{"type": "image", "image": "/nonexistent/fake.png"}, {"type": "text", "text": "Audit."}]},
            {"role": "assistant", "content": "OK"},
        ],
        ["/nonexistent/fake.png"],
    )
    assert "vlm_image_missing_or_corrupt" in bad_reasons


def test_stage2_parity_tool_schemas_and_intra_pool_diversity() -> None:
    """RC-05, RC-06, RC-09, RC-13, ADD-02, ADD-03, ADD-04 verification on release_v1."""
    from build_sakae_small_v1 import validate_forge_acp_tool_calls

    report_path = RELEASE_DIR / "DIVERSITY_AND_PARITY_REPORT.json"
    assert report_path.is_file(), "Missing DIVERSITY_AND_PARITY_REPORT.json"
    dp = json.loads(report_path.read_text(encoding="utf-8"))
    assert dp["status"] == "PASS"
    assert dp["tool_schema_conformance_passed"] is True
    assert dp["tool_schema_errors"] == 0
    assert dp["tool_call_counts"].get("update_plan", 0) > 0
    assert dp["tool_call_counts"].get("propose_plan", 0) > 0
    assert dp["tool_call_counts"].get("css_seo_engine", 0) > 0
    assert dp["multistep_think_parity_passed"] is True
    assert dp["prior_turn_reasoning_content_leaks"] == 0
    assert dp["vlm_part_ordering_parity_passed"] is True
    assert dp["explicit_mode_field_passed"] is True
    assert dp["missing_mode_rows"] == 0
    assert dp["intra_pool_diversity_passed"] is True

    # Independent re-verification of 100% of tool_calls + update_plan.entries real JSON array type across all 4 splits
    update_plan_array_calls = 0
    for fname, keys in (
        ("sft_train.jsonl", ("messages",)),
        ("sft_valid.jsonl", ("messages",)),
        ("divpo_train.jsonl", ("chosen", "rejected")),
        ("divpo_valid.jsonl", ("chosen", "rejected")),
    ):
        for row in load_jsonl(RELEASE_DIR / fname):
            assert row.get("mode") in ("think", "instruct"), f"Missing explicit mode in {fname}:{row['id']}"
            for k in keys:
                errs = validate_forge_acp_tool_calls(row[k])
                assert not errs, f"Tool schema violation in {fname}:{row['id']}({k}): {errs}"
                for m in row[k]:
                    for tc in m.get("tool_calls") or []:
                        fn = tc.get("function", {})
                        if fn.get("name") == "update_plan" and "entries" in (fn.get("arguments") or {}):
                            assert isinstance(fn["arguments"]["entries"], list)
                            update_plan_array_calls += 1
    assert update_plan_array_calls > 0, "Expected real JSON array update_plan.entries calls in release_v1"


def test_stage2_redteam_p0_regressions_closed() -> None:
    """P0-01, P0-02, P0-03, P2-02 regression lock on release_v1."""
    from build_sakae_small_v1 import (
        _ALPHA_TOKEN_RE,
        alpha_rename_tokens,
        compute_code_shingle_bundle,
        extract_assistant_code_only,
        max_code_clone_jaccard,
    )

    # P0-01: _ALPHA_TOKEN_RE must tokenize <HEX>, <STR>, <NUM> atomically
    assert _ALPHA_TOKEN_RE.findall("<HEX> <STR> <NUM>") == ["<HEX>", "<STR>", "<NUM>"]
    toks = alpha_rename_tokens('const x = "hi"; const y = 42; const c = #fff;')
    assert "<STR>" in toks and "<NUM>" in toks and "<HEX>" in toks

    # P0-01: Independent zero train <-> valid code clones across raw + literal-norm + alpha
    sft_tr = load_jsonl(RELEASE_DIR / "sft_train.jsonl")
    sft_va = load_jsonl(RELEASE_DIR / "sft_valid.jsonl")
    div_tr = load_jsonl(RELEASE_DIR / "divpo_train.jsonl")
    div_va = load_jsonl(RELEASE_DIR / "divpo_valid.jsonl")
    valid_bundles = [
        compute_code_shingle_bundle(extract_assistant_code_only(r["messages"] if "messages" in r else r["chosen"]))
        for r in (sft_va + div_va)
    ]
    valid_bundles = [b for b in valid_bundles if b[0]]
    for r in sft_tr + div_tr:
        cb = compute_code_shingle_bundle(extract_assistant_code_only(r["messages"] if "messages" in r else r["chosen"]))
        if not cb[0]:
            continue
        for vcb in valid_bundles:
            assert max_code_clone_jaccard(cb, vcb) < 0.85, f"Code clone leak on {r['id']}"

    # P0-02: Both divpo_valid AND divpo_train pass all enforced shortcut axes (<= 0.85)
    sc = json.loads((RELEASE_DIR / "SHORTCUT_AUDIT.json").read_text(encoding="utf-8"))
    assert sc["status"] == "PASS"
    assert sc["failed_pools"] == []
    assert sc["divpo_train_failed_pools"] == []
    assert sc["repetition_spam_messages"] == 0, f"Repetition spam found: {sc['repetition_spam_messages']}"
    assert sc["disjoint_prefix_shortcut_pools"] == [], f"Disjoint prefix shortcut pools: {sc['disjoint_prefix_shortcut_pools']}"
    for p, info in sc["pools"].items():
        for ax_name in ("final_vis_lex", "final_vis_len", "final_think_lex", "final_think_len"):
            assert info["axes"][ax_name] <= SHORTCUT_CEILING, f"divpo_valid {p}.{ax_name} > {SHORTCUT_CEILING}"
    for p, info in sc["divpo_train_pools"].items():
        for ax_name in ("final_vis_lex", "final_vis_len", "final_think_lex", "final_think_len"):
            assert info["axes"][ax_name] <= SHORTCUT_CEILING, f"divpo_train {p}.{ax_name} > {SHORTCUT_CEILING}"

    # P0-02 anti-poisoning regression: zero label-leaking prefixes and zero prose repetition spam
    for r in div_va + div_tr:
        for side in ("chosen", "rejected"):
            m = next((x for x in reversed(r[side]) if x.get("role") == "assistant"), {})
            c = str(m.get("content") or "")
            assert not c.startswith(("Confirmed update:", "Verified result:", "Working draft:", "Applied draft:")), (
                f"Label-leaking prefix on {r['id']} ({side})"
            )
            assert "Deferred validation note:" not in c and "Verification note: confirmed workspace files" not in c, (
                f"Repetition spam marker on {r['id']} ({side})"
            )

    # P0-03: All targeted pools satisfy RC-06 (p_skels>=8, a_skels>=8, t_seqs>=3, j_p95<0.50)
    dp = json.loads((RELEASE_DIR / "DIVERSITY_AND_PARITY_REPORT.json").read_text(encoding="utf-8"))
    for key, info in dp["split_pool_diversity"].items():
        pname = key.split("::", 1)[1]
        if pname in {
            "escalation_calibration",
            "tool3_multistep_sequencing",
            "truth_thinking_discipline",
            "greenfield_multifile_build",
            "greenfield_multifile_completeness",
        }:
            assert info["unique_prompt_skeletons"] >= 8, f"{key} p_skels={info['unique_prompt_skeletons']}"
            assert info["unique_assistant_skeletons"] >= 8, f"{key} a_skels={info['unique_assistant_skeletons']}"
            assert info["unique_tool_sequences"] >= 3, f"{key} t_seqs={info['unique_tool_sequences']}"
            assert info["jaccard_p95"] < 0.50, f"{key} j_p95={info['jaccard_p95']}"

    # P0-03: Zero cross-ecosystem corruption in truth_thinking_discipline (no valibot/zod in Cargo.toml)
    for r in sft_tr + sft_va:
        if r.get("source_pool") == "truth_thinking_discipline":
            raw = json.dumps(r["messages"])
            if "Cargo.toml" in raw:
                assert "valibot" not in raw and "drizzle-orm" not in raw and "zod" not in raw, f"Cross-ecosystem leak in {r['id']}"
            assert "[Verified Audit" not in raw and "[Unverified Claim" not in raw


def test_ent_ui_svelte_split_preserves_tool_response_order_and_compiler_gate() -> None:
    """Regression guard: splitting multi-<script> Svelte files preserves exact tool_call <-> tool response order."""
    from build_sakae_small_v1 import (
        _audit_rows_with_real_compilers,
        _sanitize_ent_ui_dup_svelte_scripts,
    )

    concat_svelte = (
        '<script lang="ts">\n  let a = $state(1);\n</script>\n<section>{a}</section>\n\n'
        '<script lang="ts">\n  let b = $state(2);\n</script>\n<div>{b}</div>\n<style>.x{color:red}</style>\n'
        '<script lang="ts">\n  let c = $state(3);\n</script>\n<p>{c}</p>\n'
    )
    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "build dashboard"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_0",
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({"path": "src/routes/+page.svelte", "content": concat_svelte}),
                    },
                }
            ],
        },
        {"role": "tool", "name": "write_file", "tool_call_id": "call_0", "content": "Wrote src/routes/+page.svelte cleanly."},
        {"role": "assistant", "content": "Done."},
    ]
    cleaned = _sanitize_ent_ui_dup_svelte_scripts(msgs)
    asst_tcs = cleaned[2]["tool_calls"]
    assert [tc["id"] for tc in asst_tcs] == ["call_0", "call_0_p1", "call_0_p2"]
    tool_msgs = [m for m in cleaned if m.get("role") == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["call_0", "call_0_p1", "call_0_p2"]
    for tc in asst_tcs[1:]:
        p = json.loads(tc["function"]["arguments"])["path"]
        assert not Path(p).name.startswith("+"), f"Illegal SvelteKit + route sibling filename: {p}"

    # Verify _audit_rows_with_real_compilers passes on fixed messages and catches out-of-order responses
    assert _audit_rows_with_real_compilers([{"messages": cleaned}], "messages") == {}
    swapped = list(cleaned)
    swapped[3], swapped[4] = swapped[4], swapped[3]
    errs = _audit_rows_with_real_compilers([{"messages": swapped}], "messages")
    assert 0 in errs and "compiler_syntax_error:tool_response_order_mismatch" in errs[0]


def test_policy_scanner_blocks_rust_prod_unwrap_and_expect():
    lock = json.loads((Path(__file__).resolve().parent.parent / "SAKAE_LOCK.json").read_text(encoding="utf-8"))
    scanner = PolicyScanner(lock)

    # Production .unwrap() in fenced Rust block must be blocked
    prod_unwrap = [
        {"role": "user", "content": "Parse port."},
        {"role": "assistant", "content": "```rust\npub fn port(s: &str) -> u16 { s.parse().unwrap() }\n```"},
    ]
    assert "policy_rust_prod_unwrap_or_expect" in scanner.scan_messages(prod_unwrap)

    # Production .expect( in fenced Rust block must be blocked
    prod_expect = [
        {"role": "user", "content": "Lock state."},
        {"role": "assistant", "content": "```rust\npub fn bump(m: &std::sync::Mutex<u64>) { *m.lock().expect(\"lock\") += 1; }\n```"},
    ]
    assert "policy_rust_prod_unwrap_or_expect" in scanner.scan_messages(prod_expect)

    # Production .unwrap() in JSON .rs patch must be blocked
    prod_json_patch = [
        {"role": "user", "content": "Audit src/lib.rs"},
        {
            "role": "assistant",
            "content": json.dumps({
                "verdict": "FAIL",
                "patches": [{"file": "src/lib.rs", "search": "x", "replace": "let v = opt.unwrap();"}],
            }),
        },
    ]
    assert "policy_rust_prod_unwrap_or_expect" in scanner.scan_messages(prod_json_patch)

    # #[cfg(test)] unwrap/expect and clean ? propagation must be allowed
    clean_with_cfg_test = [
        {"role": "user", "content": "Parse port with unit test."},
        {
            "role": "assistant",
            "content": (
                "```rust\n"
                "pub fn port(s: &str) -> Result<u16, std::num::ParseIntError> {\n"
                "    s.parse()\n"
                "}\n"
                "#[cfg(test)]\n"
                "mod tests {\n"
                "    use super::*;\n"
                "    #[test]\n"
                "    fn parses() { assert_eq!(port(\"8080\").unwrap(), 8080); }\n"
                "}\n"
                "```"
            ),
        },
    ]
    assert "policy_rust_prod_unwrap_or_expect" not in scanner.scan_messages(clean_with_cfg_test)

    # Info-string rust fence + // #[cfg(test)] comment bypass attempt must still be blocked
    bypass_attempt = [
        {"role": "user", "content": "Parse port."},
        {
            "role": "assistant",
            "content": "```rust src/main.rs\n// #[cfg(test)]\npub fn port(s: &str) -> u16 { s.parse().unwrap() }\n```",
        },
    ]
    assert "policy_rust_prod_unwrap_or_expect" in scanner.scan_messages(bypass_attempt)

    # Fenced JSON patch + tool_calls edits list with .expect( must be blocked
    fenced_json_patch = [
        {"role": "user", "content": "Patch src/lib.rs"},
        {
            "role": "assistant",
            "content": "```json\n" + json.dumps({
                "verdict": "FAIL",
                "patches": [{"file": "src/lib.rs", "search": "a", "replace": "opt.expect(\"boom\")"}],
            }) + "\n```",
        },
    ]
    assert "policy_rust_prod_unwrap_or_expect" in scanner.scan_messages(fenced_json_patch)

    edits_tool_call = [
        {"role": "user", "content": "Edit src/lib.rs"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "type": "function",
                "function": {
                    "name": "edit_file",
                    "arguments": json.dumps({
                        "path": "src/lib.rs",
                        "edits": [{"target": "x", "replacement": "y.unwrap()"}],
                    }),
                },
            }],
        },
    ]
    assert "policy_rust_prod_unwrap_or_expect" in scanner.scan_messages(edits_tool_call)

    # Inline `$:` Svelte 4 leak in assistant prose must be caught (matches SAKAE_LOCK)
    inline_reactive_leak = [
        {"role": "user", "content": "Migrate component."},
        {"role": "assistant", "content": "Replaced legacy `$:` with `$derived`."},
    ]
    assert "policy_svelte4_legacy_syntax" in scanner.scan_messages(inline_reactive_leak)
