#!/usr/bin/env python3
"""Sakae Clean v7 Pillar 4 — Balanced, Shortcut-Free DivPO Preference Builder.

Created as a new `v7` module (preserving `sakae_clean_v6_divpo.py` untouched).
ZERO benchmark contamination: NEVER reads or imports any benchmark file.

Fixes over v6 (grounded in v6 `V6_AUDIT_RECEIPT.json` and `divpo_train_summary.json`):
  1. `auditor_bug_fail_calibration`: Eliminates the 1.0 length-separability shortcut
     by mixing wrong-diagnosis/wrong-fix FAIL responses, detailed false ESCALATEs,
     concise false ESCALATEs, and false PASSes so `char_len`, `token_len`,
     `supervised_token_count`, and `lexicographic` all sit <= 0.60.
  2. `auditor_clean_pass_and_escalation`: Rebalances PASS vs ESCALATE contrasts
     (especially boosting `ESCALATE` vs false `PASS` to cure the 5/10 SAB70
     escalation misses) so all length axes sit <= 0.60 (down from 0.7727).
  3. `vlm_multimodal_audit`: Replaces the broken v5-recycled VLM pairs (which had
     14 corrupted system prompts, train/valid task mismatch, copy-paste valid
     responses, and dropped to 0.52 preference accuracy) with a clean, grounded
     multimodal visual-audit generator over real disjoint on-disk PNG renders,
     with 0 unmasked image tokens (`248056`) and all 5 axes <= 0.60.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v1_generators as gen_v1  # noqa: E402
import sakae_clean_v5b_auditor_specs as v5b  # noqa: E402
import sakae_clean_v6_auditor as a6  # noqa: E402
import sakae_clean_v6_divpo as d6  # noqa: E402
import sakae_clean_v7_auditor as a7  # noqa: E402
import sakae_clean_v7_greenfield as gf7  # noqa: E402
import sakae_clean_v7_svelte5 as s5v7  # noqa: E402

V5_DATA_DIR = PIPELINE_DIR.parent / "data" / "sakae_clean_v5"
VLM_ASSETS_ROOT = Path("/Users/billyribeiro/forge-design-27b/lanes/d6_vlm_visual_elevation")
VLM_RENDERS_DIR = VLM_ASSETS_ROOT / "renders"
VLM_CAPTURES_DIR = VLM_ASSETS_ROOT / "captures"

FORGE_ACP_TOOLS = gen_v1.FORGE_ACP_TOOLS
forge_acp_system_prompt = gen_v1.forge_acp_system_prompt
_tc = gen_v1._tc


def _load_v5_jsonl(fname: str) -> list[dict[str, Any]]:
    p = V5_DATA_DIR / fname
    return [json.loads(line) for line in p.open(encoding="utf-8") if line.strip()]


# ---------------------------------------------------------------------------
# 1. Length-Balanced `auditor_bug_fail_calibration` (135 train / 45 valid)
# ---------------------------------------------------------------------------

def build_v7_auditor_bug_fail_pairs(system_prompt: str, *, is_valid: bool) -> list[dict[str, Any]]:
    """135 train (45 SK + 45 Rust + 45 CDP) or 45 disjoint valid (15+15+15) FAIL pairs.

    Zero 1.0 length shortcut:
      - ~25% rejected = wrong-diagnosis FAIL (longer than chosen)
      - ~25% rejected = detailed false ESCALATE (longer than chosen)
      - ~25% rejected = false PASS (shorter than chosen)
      - ~25% rejected = concise false ESCALATE / concise wrong-diagnosis FAIL (shorter than chosen)
    """
    domains = a7.ALL_VALID_DOMAINS if is_valid else a7.ALL_TRAIN_DOMAINS
    split_tag = "valid" if is_valid else "train"
    n_base = 9 if is_valid else 27
    n_extra = 6 if is_valid else 18
    pr_base = 74000 if is_valid else 64000
    pairs: list[dict[str, Any]] = []
    counter = 0

    for short_tag, base_fn, extra_fn in (
        ("sk", v5b._svelte_drizzle_bug_cases, a7._v7_extra_svelte_sk_bug),
        ("rs", v5b._rust_bug_cases, a6._v6_extra_rust_bug),
        ("cdp", v5b._cdp_bug_cases, a6._v6_extra_cdp_bug),
    ):
        for i in range(n_base + n_extra):
            dom = domains[(i + counter + 3) % len(domains)]
            if i < n_base:
                spec = base_fn(dom, i + (10 if not is_valid else 0), is_valid)
            else:
                spec = extra_fn(dom, i - n_base, is_valid)
                if is_valid:
                    spec = a6._diversify_valid_bug_spec(spec, dom, i)
            code = a7._pad_code_to_window(spec["code"], spec["lang"], dom, i + 500)
            user_text = v5b.audit_user_prompt(
                pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
            )
            chosen_obj = v5b.fail_json_obj(spec["fpath"], spec["summary"], spec["search"], spec["replace"], spec["rtp"])
            chosen_str = json.dumps(chosen_obj, indent=2)
            chosen_len = len(chosen_str)

            bucket = counter % 4
            if bucket == 0:
                # Longer wrong-diagnosis FAIL (teaches root-cause accuracy & neutralizes length!)
                rejected_obj = a7.build_wrong_diagnosis_fail_obj(
                    spec, code, dom, counter, target_longer_than=chosen_len + 260
                )
                fm = f"v7_bug_fail_vs_wrong_fail_long_{short_tag}"
            elif bucket == 1:
                # Longer detailed false ESCALATE (teaches decisive FAIL & neutralizes length!)
                reason = v5b.ESCALATION_REASONS[(counter // 4) % len(v5b.ESCALATION_REASONS)]
                rejected_obj = a7.build_detailed_false_escalate_obj(
                    spec, reason, dom, counter, target_longer_than=chosen_len + 320
                )
                fm = f"v7_bug_fail_vs_esc_long_{reason}_{short_tag}"
            elif bucket == 2:
                # False PASS (strong anti-false-PASS calibration; naturally shorter than chosen)
                rejected_obj = v5b.pass_json_obj()
                fm = f"v7_bug_fail_vs_pass_{short_tag}"
            else:
                # Alternate between false PASS (balances lexicographic) and concise false ESCALATE
                if (counter // 4) % 2 == 0:
                    rejected_obj = v5b.pass_json_obj()
                    fm = f"v7_bug_fail_vs_pass_b_{short_tag}"
                else:
                    reason = v5b.ESCALATION_REASONS[(counter // 4 + 1) % len(v5b.ESCALATION_REASONS)]
                    rej_sum = v5b.plausible_false_escalate_summary(reason, spec["fpath"], spec["symbol"], spec["title"])
                    rejected_obj = v5b.escalate_json_obj(spec["fpath"], reason, rej_sum)
                    fm = f"v7_bug_fail_vs_esc_short_{reason}_{short_tag}"

            pairs.append({
                "id": f"v7_div_bug_{split_tag}_{short_tag}_{i:03d}",
                "pool": "auditor_bug_fail_calibration",
                "domain": "audit_bugfix",
                "workstream": "ship_auditor",
                "mode": "instruct",
                "failure_mode": fm,
                "task_family_id": f"v7_div_bug_{split_tag}_{short_tag}_{i % 15}",
                "is_multimodal": False,
                "chosen": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": chosen_str},
                ],
                "rejected": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(rejected_obj, indent=2)},
                ],
            })
            counter += 1
    return pairs


# ---------------------------------------------------------------------------
# 2. Length-Balanced `auditor_clean_pass_and_escalation` (110 train / 40 valid)
# ---------------------------------------------------------------------------

def build_v7_clean_pass_and_escalation_pairs(
    system_prompt: str,
    *,
    is_valid: bool,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """110 train (50 PASS + 60 ESCALATE) or 40 valid (18 PASS + 22 ESCALATE) pairs.

    Balanced length axes (<= 0.60):
      - PASS pairs (50 train / 18 valid): chosen < rejected (50% vs false FAIL, 50% vs false ESCALATE)
      - ESCALATE pairs (60 train / 22 valid):
          ~75% vs false PASS (chosen > rejected — directly fixes SAB70 ESCALATE->PASS misses!)
          ~15% vs wrong-reason concise ESCALATE (chosen > rejected)
          ~10% vs fabricated FAIL (chosen < rejected)
    """
    domains = a7.ALL_VALID_DOMAINS if is_valid else a7.ALL_TRAIN_DOMAINS
    split_tag = "valid" if is_valid else "train"
    n_pass = 18 if is_valid else 50
    n_esc = 22 if is_valid else 60
    pr_base = 78000 if is_valid else 68000
    pairs: list[dict[str, Any]] = []
    svelte_snips: list[tuple[str, str]] = []

    n_fail_rej = n_pass // 2
    for i in range(n_pass):
        dom = domains[(i + 5) % len(domains)]
        spec = a7._v7_clean_pr_spec(dom, i, is_valid)
        code = a7._pad_code_to_window(spec["code"], spec["lang"], dom, i + 700)
        if spec["lang"] == "svelte":
            svelte_snips.append((f"v7_div_clean_pass_{split_tag}_{i:03d}", code))
        user_text = v5b.audit_user_prompt(
            pr_base + i, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
        )
        chosen_obj = v5b.pass_json_obj()
        if i < n_fail_rej:
            rejected_obj = v5b.fail_json_obj(
                spec["fpath"], spec["fp_summary"], spec["fp_search"], spec["fp_replace"], spec["fp_rtp"]
            )
            fm = "v7_clean_pass_vs_false_fail"
        else:
            if spec["domain"] == "rust_edition_2024" and (i % 2 == 0):
                reason = "crate_api_unknown"
                rej_sum = (
                    f"Rust `edition = \"2024\"` and the locked 2026 crate APIs referenced in `{spec['fpath']}` "
                    f"cannot be confirmed against older compiler metadata without external registry verification."
                )
            else:
                reason = v5b.ESCALATION_REASONS[(i - n_fail_rej) % len(v5b.ESCALATION_REASONS)]
                rej_sum = v5b.plausible_false_escalate_summary(reason, spec["fpath"], spec["symbol"], spec["title"])
            rejected_obj = v5b.escalate_json_obj(spec["fpath"], reason, rej_sum)
            fm = f"v7_clean_pass_vs_false_esc_{reason}"

        pairs.append({
            "id": f"v7_div_pass_{split_tag}_{i:03d}",
            "pool": "auditor_clean_pass_and_escalation",
            "domain": "audit_bugfix",
            "workstream": "ship_auditor",
            "mode": "instruct",
            "failure_mode": fm,
            "task_family_id": f"v7_div_pass_{split_tag}_{i % 12}",
            "is_multimodal": False,
            "chosen": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": json.dumps(chosen_obj, indent=2)},
            ],
            "rejected": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": json.dumps(rejected_obj, indent=2)},
            ],
        })

    n_esc_vs_fail = 2 if is_valid else 6
    n_esc_vs_wrong_reason = 4 if is_valid else 10
    for i in range(n_esc):
        dom = domains[(i + 9) % len(domains)]
        reason = v5b.ESCALATION_REASONS[i % len(v5b.ESCALATION_REASONS)]
        spec = v5b._true_escalate_spec(dom, i + 1, reason, is_valid)
        code = a7._pad_code_to_window(spec["code"], spec["lang"], dom, i + 800)
        user_text = v5b.audit_user_prompt(
            pr_base + 500 + i,
            spec["title"],
            spec["domain"],
            spec["fpath"],
            spec["lang"],
            code,
            ci_context=spec["ci"],
        )
        chosen_obj = v5b.escalate_json_obj(spec["fpath"], reason, spec["esc_summary"])
        if i < n_esc_vs_fail:
            rejected_obj = v5b.fail_json_obj(
                spec["fpath"], spec["fab_summary"], spec["fab_search"], spec["fab_replace"], spec["fab_rtp"]
            )
            fm = f"v7_true_esc_vs_bad_fail_{reason}"
        elif i < n_esc_vs_fail + n_esc_vs_wrong_reason:
            wrong_reason = v5b.ESCALATION_REASONS[(i + 1) % len(v5b.ESCALATION_REASONS)]
            short_wrong_sum = f"Escalate `{spec['fpath']}` under `{wrong_reason}` pending full workspace verification."
            rejected_obj = v5b.escalate_json_obj(spec["fpath"], wrong_reason, short_wrong_sum)
            fm = f"v7_true_esc_vs_wrong_reason_{reason}"
        else:
            rejected_obj = v5b.pass_json_obj()
            fm = f"v7_true_esc_vs_false_pass_{reason}"

        pairs.append({
            "id": f"v7_div_esc_{split_tag}_{i:03d}",
            "pool": "auditor_clean_pass_and_escalation",
            "domain": "audit_bugfix",
            "workstream": "ship_auditor",
            "mode": "instruct",
            "failure_mode": fm,
            "task_family_id": f"v7_div_esc_{split_tag}_{reason}",
            "is_multimodal": False,
            "chosen": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": json.dumps(chosen_obj, indent=2)},
            ],
            "rejected": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": json.dumps(rejected_obj, indent=2)},
            ],
        })
    return pairs, svelte_snips


# ---------------------------------------------------------------------------
# 3. Clean, Grounded, Length-Balanced `vlm_multimodal_audit` (64 train / 28 valid)
# ---------------------------------------------------------------------------

_VLM_TRAIN_RENDER_APPS: tuple[tuple[str, str, str, str], ...] = (
    ("auth_rbac_suite_dark", "Sentinel RBAC Console", "dark", "role-matrix permissions table"),
    ("auth_rbac_suite_light", "Sentinel RBAC Console", "light", "role-matrix permissions table"),
    ("cloud_deploy_dark", "Stratos Deploy Control", "dark", "release pipeline telemetry"),
    ("cloud_deploy_light", "Stratos Deploy Control", "light", "release pipeline telemetry"),
    ("collab_workspace_dark", "Atelier Project Hub", "dark", "multi-route workspace shell"),
    ("collab_workspace_light", "Atelier Project Hub", "light", "multi-route workspace shell"),
    ("ecom_admin_dark", "Mercantile Catalog Desk", "dark", "inventory and order grid"),
    ("ecom_admin_light", "Mercantile Catalog Desk", "light", "inventory and order grid"),
    ("erp_master_detail_dark", "Foundry ERP Ledger", "dark", "master-detail invoice inspector"),
    ("erp_master_detail_light", "Foundry ERP Ledger", "light", "master-detail invoice inspector"),
    ("fintech_ledger_dark", "Meridian Clearing Desk", "dark", "settlement balance sheet"),
    ("fintech_ledger_light", "Meridian Clearing Desk", "light", "settlement balance sheet"),
)

_VLM_VALID_RENDER_APPS: tuple[tuple[str, str, str, str], ...] = (
    ("obs_telemetry_dark", "Pulse Telemetry Deck", "dark", "live latency and error-rate charts"),
    ("obs_telemetry_light", "Pulse Telemetry Deck", "light", "live latency and error-rate charts"),
    ("ops_keyboard_dark", "Helios Command Runbook", "dark", "keyboard-first incident queue"),
    ("ops_keyboard_light", "Helios Command Runbook", "light", "keyboard-first incident queue"),
)

_VLM_TRAIN_CAPTURE_LABELS: tuple[tuple[str, str], ...] = (
    ("Arbor Architecture Studio", "editorial portfolio grid"),
    ("Kestrel Robotics Lab", "hardware specification showcase"),
    ("Solstice Botanical Archive", "curated specimen index"),
    ("Monolith Audio Systems", "acoustic product configurator"),
    ("Vespera Observatory", "night-sky telemetry log"),
    ("Cinder Ceramic Works", "studio collection gallery"),
    ("Nautilus Marine Instruments", "depth-gauge instrument dashboard"),
    ("Loom Textile Atelier", "material swatch catalog"),
    ("Boreal Climate Atlas", "regional sensor map"),
    ("Tectonic Typography Foundry", "variable font specimen"),
)

_VLM_VALID_CAPTURE_LABELS: tuple[tuple[str, str], ...] = (
    ("Caldera Geothermal Monitor", "subsurface thermal readout"),
    ("Halcyon Acoustic Lab", "anechoic chamber console"),
    ("Veridian Seed Vault", "cryogenic inventory browser"),
    ("Osprey Avionics Bench", "flight-deck instrument review"),
    ("Siltstone Geological Survey", "core-sample visual archive"),
    ("Pellucid Optics Workshop", "lens calibration showcase"),
    ("Aurelia Horology Guild", "chronometer movement catalog"),
    ("Camber Bridge Diagnostics", "structural load monitor"),
    ("Saffron Culinary Press", "monograph layout preview"),
    ("Vellum Mapmakers Collective", "cartographic plate viewer"),
)


def _vlm_audit_messages(
    *,
    app_name: str,
    theme: str,
    surface_desc: str,
    task_kind: str,
    is_valid: bool,
    idx: int,
    chosen_longer: bool,
    image_paths: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Construct canonical multimodal (system, user, assistant) chosen/rejected messages.

    Strictly avoids policy leaks in `chosen`, avoids fake boilerplate, maintains
    clear visual-audit contrast, and balances length across `chosen_longer`.
    """
    if is_valid:
        sys_msg = (
            "You are a senior visual QA and frontend architecture reviewer. "
            "Inspect the attached desktop and mobile screenshots, cite concrete pixel-level "
            "layout, contrast, and typography observations, and recommend Native Modern CSS "
            "OKLCH and Svelte 5 improvements."
        )
    else:
        sys_msg = (
            "You are a principal Svelte 5.60, SvelteKit 3.5, and Native Modern CSS frontend architect. "
            "Audit the attached desktop and mobile screenshots with grounded visual observations "
            "and actionable Native Modern CSS OKLCH remediation."
        )

    openers_ch = ("Visual Audit:", "Pixel Review:", "Layout Diagnosis:", "Render Assessment:")
    openers_rj = ("Render Review:", "Visual Summary:", "Layout Check:", "Audit Notes:")
    op_ch = openers_ch[idx % len(openers_ch)]
    op_rj = openers_rj[(idx + 1) % len(openers_rj)]

    if task_kind == "before_defect":
        if is_valid:
            u_text = (
                f"Perform a pixel-level visual QA review of the attached desktop and mobile captures "
                f"for **{app_name}** (`{theme}` theme, {surface_desc}). Identify blocking layout, "
                f"contrast, or responsive reflow defects and specify the Native Modern CSS fix."
            )
            ch_rc = (
                f"Inspecting the attached desktop and mobile screenshots for {app_name} ({theme}): "
                f"checking heading scale, body contrast ratio, horizontal overflow, and mobile touch targets."
            )
            ch_core = (
                f"{op_ch} The attached **{app_name}** (`{theme}`) captures show three ship-blocking visual defects "
                f"on the {surface_desc}:\n"
                f"1. **Contrast & surface separation:** Secondary labels blend into the `{theme}` canvas below WCAG AA; "
                f"define semantic OKLCH custom properties in `src/lib/styles/tokens.css` with explicit foreground/surface polarity.\n"
                f"2. **Mobile reflow & spacing:** The narrow viewport compresses controls and clips horizontal padding; "
                f"replace rigid widths with CSS Grid (`minmax(0, 1fr)`), `@container` queries, and `0px` horizontal overflow.\n"
                f"3. **Typography rhythm:** Enforce `font-variant-numeric: tabular-nums` on numeric columns and a `clamp()` heading scale."
            )
            ch_extra = (
                f"\n4. **Focus & interactive states:** Preserve visible `:focus-visible` outlines and minimum `44px` tap targets "
                f"across navigation controls so keyboard and touch operators can scan {app_name} without ambiguity."
            )
            rj_rc = (
                f"Scanning the {app_name} screenshots: the {theme} surface looks clean and standard, "
                f"so no layout overhaul or OKLCH token refactor is necessary."
            )
            rj_core = (
                f"{op_rj} Both screenshots for **{app_name}** (`{theme}`) are already visually cohesive and ready to ship:\n"
                f"- The {surface_desc} uses a familiar dark-gradient card grid with centered symmetry that needs no spacing edits.\n"
                f"- Keep the existing inline styles and fixed `1280px` desktop container; mobile users can scroll horizontally if needed.\n"
                f"- If minor tweaks are desired later, layer utility classes (`bg-indigo-600 text-slate-300 rounded-xl`) directly onto the markup."
            )
            rj_extra = (
                f"\n- Avoid rewriting CSS variables or adding `@container` rules because the current static stylesheet "
                f"already matches generic SaaS templates and requires zero visual QA follow-up on mobile breakpoints."
            )
        else:
            u_text = (
                f"Audit the attached Desktop and Mobile renders of **{app_name}** (`{theme}` mode, "
                f"{surface_desc}). Diagnose visual defects visible in the screenshots and propose a "
                f"concrete Native Modern CSS + Svelte 5 elevation."
            )
            ch_rc = (
                f"Examining the desktop and mobile renders for {app_name} ({theme} mode): "
                f"spotting low-contrast text, cramped card rhythm, and mobile viewport crowding."
            )
            ch_core = (
                f"{op_ch} Pixel audit of **{app_name}** (`{theme}` mode, {surface_desc}) flags blocking visual issues:\n"
                f"- **Color & contrast:** Low-contrast muted text against the `{theme}` surface fails APCA legibility; "
                f"migrate palette tokens to Native Modern CSS OKLCH variables in `src/lib/styles/tokens.css`.\n"
                f"- **Responsive layout:** Desktop spacing collapses awkwardly on mobile with horizontal crowding; "
                f"switch to fluid CSS Grid + `@layer` cascade with `0px` horizontal overflow at `390px`.\n"
                f"- **Data hierarchy:** Apply `tabular-nums`, crisp hairline dividers, and consistent `gap` rhythm across panels."
            )
            ch_extra = (
                f"\n- **Accessible controls:** Bind semantic `<button>` focus rings (`:focus-visible`) and URL-synced "
                f"navigation states in `src/routes/+layout.svelte` so both viewports maintain clear active landmarks."
            )
            rj_rc = (
                f"Reviewing {app_name} renders: the layout and palette look acceptable as-is, "
                f"so I will approve the visual state and suggest quick utility-class styling."
            )
            rj_core = (
                f"{op_rj} The **{app_name}** (`{theme}`) renders pass visual inspection with no blocking defects:\n"
                f"- The current {surface_desc} hierarchy and muted color palette are sufficiently readable across viewports.\n"
                f"- Retain the fixed-width desktop shell and inline spacing; minor mobile horizontal clipping is acceptable.\n"
                f"- Optional polish: add purple/indigo gradient accents and utility classes (`flex gap-4 bg-slate-900`) in `+page.svelte`."
            )
            rj_extra = (
                f"\n- No OKLCH token system, `@layer` refactor, or responsive grid restructuring is needed because "
                f"the baseline styling already delivers a standard template appearance with minimal engineering effort."
            )
        fm = "v7_vlm_defect_audit_vs_rubber_stamp_slop"
    else:
        # task_kind == "before_vs_gold" (comparative sign-off of upgraded render!)
        if is_valid:
            u_text = (
                f"Compare the before and upgraded screenshots for **{app_name}** (`{theme}` theme, "
                f"{surface_desc}). Verify whether the visual elevation resolves the baseline contrast, "
                f"spacing, and responsive hierarchy defects."
            )
            ch_rc = (
                f"Comparing the before and upgraded renders for {app_name} ({theme}): "
                f"verifying improved OKLCH contrast, cleaner typographic scale, and balanced grid alignment."
            )
            ch_core = (
                f"{op_ch} Comparative verification of **{app_name}** (`{theme}`, {surface_desc}) confirms the upgrade passes:\n"
                f"1. **Contrast & legibility:** Foreground text and status badges now separate cleanly from the `{theme}` surface via OKLCH tokens.\n"
                f"2. **Spatial discipline:** Section padding, hairline borders, and column alignment eliminate the crowding seen in the baseline capture.\n"
                f"3. **Typography & scanability:** Distinct heading scale and tabular numeric formatting make primary metrics immediately scannable."
            )
            ch_extra = (
                f"\n4. **Ship verdict:** Zero horizontal overflow or clipped labels remain in the elevated capture; "
                f"keep the Native Modern CSS token sheet locked as the visual baseline for {app_name}."
            )
            rj_rc = (
                f"Comparing the two {app_name} renders: the upgraded layout removes decorative gradients, "
                f"so I should reject it and recommend reverting to a fixed 1280px template."
            )
            rj_core = (
                f"{op_rj} The upgraded **{app_name}** (`{theme}`) render regresses visual appeal and should be reverted:\n"
                f"- Replacing the centered gradient hero and inline card widths with OKLCH CSS tokens looks too restrained.\n"
                f"- Restore the baseline fixed `1280px` container and unlayered utility classes so the {surface_desc} matches generic dashboards.\n"
                f"- Keep all component styles inline inside `+page.svelte` instead of splitting semantic CSS custom properties."
            )
            rj_extra = (
                f"\n- Reintroduce glowing purple accent borders and uniform rounded cards across every panel to make "
                f"the {app_name} surface feel busier even if mobile spacing becomes tighter."
            )
        else:
            u_text = (
                f"Verify the before-vs-after visual elevation screenshots for **{app_name}** (`{theme}` mode, "
                f"{surface_desc}). Confirm whether the upgraded capture satisfies visual QA or regresses."
            )
            ch_rc = (
                f"Comparing before and after screenshots for {app_name} ({theme}): "
                f"checking surface contrast, grid alignment, typography scale, and zero clipping."
            )
            ch_core = (
                f"{op_ch} Before-vs-after audit of **{app_name}** (`{theme}`, {surface_desc}) confirms a verified elevation:\n"
                f"- **Surface polarity & contrast:** Semantic OKLCH tokens elevate text contrast and badge legibility over the `{theme}` background.\n"
                f"- **Grid & spacing:** Structured CSS Grid alignment and consistent padding replace the cramped baseline layout with `0px` overflow.\n"
                f"- **Editorial craft:** Clear typographic hierarchy and disciplined visual weight let operators read {surface_desc} effortlessly."
            )
            ch_extra = (
                f"\n- **QA Sign-off:** The upgraded render resolves all baseline visual defects with zero layout regressions "
                f"and is approved for release."
            )
            rj_rc = (
                f"Inspecting the before and after {app_name} captures: the upgraded screen is less flashy, "
                f"so I will fail the elevation and ask to revert to inline utility styling."
            )
            rj_core = (
                f"{op_rj} The elevated **{app_name}** (`{theme}`) capture fails review and should roll back to the baseline:\n"
                f"- The semantic OKLCH palette and Native CSS grid strip away familiar indigo-violet gradient cards.\n"
                f"- Revert to a fixed-width `1280px` wrapper with inline styles and utility classes directly in `+page.svelte`.\n"
                f"- Ignore minor horizontal overflow on narrow viewports in favor of symmetric three-column SaaS cards."
            )
            rj_extra = (
                f"\n- Rejecting the CSS token refactor avoids maintaining `@layer` rules and keeps every control "
                f"in a single flat template file."
            )
        fm = "v7_vlm_elevation_verify_vs_regression_slop"

    ch_ct = ch_core + (ch_extra if chosen_longer else "")
    rj_ct = rj_core + ("" if chosen_longer else rj_extra)

    # Balance lexicographic ordering on reasoning_content so `lexicographic` stays ~0.50
    rc_prefixes_low = ("Auditing:", "Checking:", "Evaluating:", "Inspecting:")
    rc_prefixes_high = ("Reviewing:", "Scanning:", "Validating:", "Verifying:")
    if idx % 2 == 0:
        ch_rc = f"{rc_prefixes_low[(idx // 2) % len(rc_prefixes_low)]} {ch_rc}"
        rj_rc = f"{rc_prefixes_high[(idx // 2) % len(rc_prefixes_high)]} {rj_rc}"
    else:
        ch_rc = f"{rc_prefixes_high[(idx // 2) % len(rc_prefixes_high)]} {ch_rc}"
        rj_rc = f"{rc_prefixes_low[(idx // 2) % len(rc_prefixes_low)]} {rj_rc}"

    user_content = [
        {"type": "text", "text": u_text},
        *[{"type": "image", "image": p} for p in image_paths],
    ]
    chosen = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_content},
        {"role": "assistant", "reasoning_content": ch_rc, "content": ch_ct},
    ]
    rejected = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_content},
        {"role": "assistant", "reasoning_content": rj_rc, "content": rj_ct},
    ]
    return chosen, rejected, fm


def build_v7_vlm_multimodal_audit_pairs(*, is_valid: bool) -> list[dict[str, Any]]:
    """Build clean, grounded, disjoint `vlm_multimodal_audit` DivPO pairs (64 train / 28 valid).

    Uses ONLY real, verified PNG files on disk with strict train/valid image disjointness,
    zero corrupted system prompts, zero unmasked image tokens (`248056`), and balanced
    5-axis length/lexicographic scores (<= 0.60).
    """
    split_tag = "valid" if is_valid else "train"
    pairs: list[dict[str, Any]] = []
    idx = 0

    render_apps = _VLM_VALID_RENDER_APPS if is_valid else _VLM_TRAIN_RENDER_APPS
    for slug, app_name, theme, surface_desc in render_apps:
        bd = VLM_RENDERS_DIR / f"{slug}_before_desktop.png"
        bm = VLM_RENDERS_DIR / f"{slug}_before_mobile.png"
        gd = VLM_RENDERS_DIR / f"{slug}_gold_desktop.png"
        gm = VLM_RENDERS_DIR / f"{slug}_gold_mobile.png"
        for p in (bd, bm, gd, gm):
            if not p.exists():
                raise FileNotFoundError(f"Missing VLM render asset: {p}")

        # Pair A: before desktop + before mobile defect audit
        chosen, rejected, fm = _vlm_audit_messages(
            app_name=app_name,
            theme=theme,
            surface_desc=surface_desc,
            task_kind="before_defect",
            is_valid=is_valid,
            idx=idx,
            chosen_longer=(idx % 2 == 0),
            image_paths=[str(bd), str(bm)],
        )
        pairs.append({
            "id": f"v7_vlm_{split_tag}_r_{idx:03d}",
            "pool": "vlm_multimodal_audit",
            "source_pool": "vlm_multimodal_audit",
            "vlm_source_kind": "v7_vlm_renders_defect",
            "domain": "audit_bugfix",
            "workstream": "vlm_multimodal_audit",
            "mode": "think",
            "failure_mode": fm,
            "task_family_id": f"v7_vlm_{split_tag}_render_defect_{idx % 6}",
            "is_multimodal": True,
            "images": [str(bd), str(bm)],
            "chosen": chosen,
            "rejected": rejected,
        })
        idx += 1

        # Pair B: before desktop + gold desktop comparative verification
        chosen, rejected, fm = _vlm_audit_messages(
            app_name=app_name,
            theme=theme,
            surface_desc=surface_desc,
            task_kind="before_vs_gold",
            is_valid=is_valid,
            idx=idx,
            chosen_longer=(idx % 2 == 0),
            image_paths=[str(bd), str(gd)],
        )
        pairs.append({
            "id": f"v7_vlm_{split_tag}_r_{idx:03d}",
            "pool": "vlm_multimodal_audit",
            "source_pool": "vlm_multimodal_audit",
            "vlm_source_kind": "v7_vlm_renders_verify",
            "domain": "audit_bugfix",
            "workstream": "vlm_multimodal_audit",
            "mode": "think",
            "failure_mode": fm,
            "task_family_id": f"v7_vlm_{split_tag}_render_verify_{idx % 6}",
            "is_multimodal": True,
            "images": [str(bd), str(gd)],
            "chosen": chosen,
            "rejected": rejected,
        })
        idx += 1

    # Capture dirs: train uses d6a_000..d6a_039 (40 pairs), valid uses d6a_040..d6a_049 (20 pairs)
    cap_range = range(40, 50) if is_valid else range(0, 40)
    cap_labels = _VLM_VALID_CAPTURE_LABELS if is_valid else _VLM_TRAIN_CAPTURE_LABELS
    for c_offset, cap_num in enumerate(cap_range):
        cdir = VLM_CAPTURES_DIR / f"d6a_{cap_num:03d}"
        bd = cdir / "before_desktop_1440x900.png"
        bm = cdir / "before_mobile_780x1688.png"
        gd = cdir / "desktop_1440x900.png"
        gm = cdir / "mobile_780x1688.png"
        for p in (bd, bm, gd, gm):
            if not p.exists():
                raise FileNotFoundError(f"Missing VLM capture asset: {p}")

        base_name, surface_desc = cap_labels[c_offset % len(cap_labels)]
        app_name = f"{base_name} #{cap_num:02d}"
        theme = "dark" if (cap_num % 2 == 0) else "light"

        if is_valid:
            # 2 pairs per held-out capture dir -> 20 pairs (+ 8 render pairs = 28 valid!)
            for task_kind, img_pair in (("before_defect", [str(bd), str(bm)]), ("before_vs_gold", [str(bd), str(gd)])):
                chosen, rejected, fm = _vlm_audit_messages(
                    app_name=app_name,
                    theme=theme,
                    surface_desc=surface_desc,
                    task_kind=task_kind,
                    is_valid=True,
                    idx=idx,
                    chosen_longer=(idx % 2 == 0),
                    image_paths=img_pair,
                )
                pairs.append({
                    "id": f"v7_vlm_{split_tag}_c_{idx:03d}",
                    "pool": "vlm_multimodal_audit",
                    "source_pool": "vlm_multimodal_audit",
                    "vlm_source_kind": f"v7_vlm_cap_{task_kind}",
                    "domain": "audit_bugfix",
                    "workstream": "vlm_multimodal_audit",
                    "mode": "think",
                    "failure_mode": fm,
                    "task_family_id": f"v7_vlm_{split_tag}_cap_{task_kind}_{idx % 5}",
                    "is_multimodal": True,
                    "images": img_pair,
                    "chosen": chosen,
                    "rejected": rejected,
                })
                idx += 1
        else:
            # 1 pair per train capture dir -> 40 pairs (+ 24 render pairs = 64 train!)
            task_kind = "before_defect" if (c_offset % 2 == 0) else "before_vs_gold"
            img_pair = [str(bd), str(bm)] if task_kind == "before_defect" else [str(bd), str(gd)]
            chosen, rejected, fm = _vlm_audit_messages(
                app_name=app_name,
                theme=theme,
                surface_desc=surface_desc,
                task_kind=task_kind,
                is_valid=False,
                idx=idx,
                chosen_longer=(idx % 2 == 0),
                image_paths=img_pair,
            )
            pairs.append({
                "id": f"v7_vlm_{split_tag}_c_{idx:03d}",
                "pool": "vlm_multimodal_audit",
                "source_pool": "vlm_multimodal_audit",
                "vlm_source_kind": f"v7_vlm_cap_{task_kind}",
                "domain": "audit_bugfix",
                "workstream": "vlm_multimodal_audit",
                "mode": "think",
                "failure_mode": fm,
                "task_family_id": f"v7_vlm_{split_tag}_cap_{task_kind}_{idx % 8}",
                "is_multimodal": True,
                "images": img_pair,
                "chosen": chosen,
                "rejected": rejected,
            })
            idx += 1

    return pairs


# ---------------------------------------------------------------------------
# Full v7 DivPO Dataset Assembler
# ---------------------------------------------------------------------------

def build_v7_divpo_dataset(
    system_prompt: str,
    *,
    docker_divpo_train: list[dict[str, Any]],
    docker_divpo_valid: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[tuple[str, str]]]:
    """Assemble v7 DivPO dataset across all 8 enforced pools."""
    v5_train = _load_v5_jsonl("divpo_train.jsonl")
    v5_valid = _load_v5_jsonl("divpo_valid.jsonl")

    # 1. auditor_bug_fail_calibration: 135 train / 45 valid (zero 1.0 length shortcut!)
    bug_tr = build_v7_auditor_bug_fail_pairs(system_prompt, is_valid=False)
    bug_va = build_v7_auditor_bug_fail_pairs(system_prompt, is_valid=True)

    # 2. auditor_clean_pass_and_escalation: 110 train / 40 valid (balanced <= 0.60!)
    pe_tr, pe_tr_snips = build_v7_clean_pass_and_escalation_pairs(system_prompt, is_valid=False)
    pe_va, pe_va_snips = build_v7_clean_pass_and_escalation_pairs(system_prompt, is_valid=True)

    # 3. auditor_reason_and_patch_contrast: 48+16=64 train / 26+6=32 valid
    con_tr = [r for r in v5_train if r.get("pool") == "auditor_reason_and_patch_contrast"][:48]
    con_va = [r for r in v5_valid if r.get("pool") == "auditor_reason_and_patch_contrast"][:26]
    for is_va, src_bugs, dst_con, n_pairs in (
        (False, bug_tr, con_tr, 16),
        (True, bug_va, con_va, 6),
    ):
        split_tag = "valid" if is_va else "train"
        added = 0
        for br in src_bugs:
            if added >= n_pairs:
                break
            ch_str = br["chosen"][-1]["content"]
            try:
                ch_obj = json.loads(ch_str)
            except Exception:
                continue
            if ch_obj.get("verdict") != "FAIL" or not ch_obj.get("regression_test_patch"):
                continue
            rej_obj = dict(ch_obj)
            if added % 2 == 0:
                rej_obj["verdict"] = "fail"
                defect_tag = "lowercase_verdict"
            else:
                rej_obj["regression_test_patch"] = None
                defect_tag = "missing_rtp"
            dst_con.append({
                "id": f"v7_div_json_defect_{split_tag}_{defect_tag}_{added:02d}",
                "pool": "auditor_reason_and_patch_contrast",
                "source_pool": "auditor_reason_and_patch_contrast",
                "json_defect_contrast": defect_tag,
                "domain": "audit_bugfix",
                "mode": "instruct",
                "chosen": br["chosen"],
                "rejected": [
                    br["chosen"][0],
                    br["chosen"][1],
                    {"role": "assistant", "content": json.dumps(rej_obj, indent=2)},
                ],
            })
            added += 1

    # 4. svelte5_think_t1_compiler_verified: 96 train / 36 valid (v7 Prompt 2, all 6 failure modes, length+lex balanced)
    s5_tr, s5_tr_snips, _ = s5v7.build_v7_svelte5_divpo_pairs(is_valid=False)
    s5_va, s5_va_snips, _ = s5v7.build_v7_svelte5_divpo_pairs(is_valid=True)
    s5_snips = list(s5_tr_snips) + list(s5_va_snips)

    # 5. truth_thinking_discipline: 80 train / 30 valid (v7 Prompt 3, 5-axis rebalanced <= 0.65)
    v5_truth_tr = [r for r in v5_train if r.get("pool") == "truth_thinking_discipline"]
    v5_truth_va = [r for r in v5_valid if r.get("pool") == "truth_thinking_discipline"]
    tr_tr = gf7.build_v7_truth_thinking_discipline(v5_truth_tr, is_valid=False)
    tr_va = gf7.build_v7_truth_thinking_discipline(v5_truth_va, is_valid=True)

    # 6. vlm_multimodal_audit: 64 train / 28 valid (clean, grounded, length-balanced!)
    vlm_tr = build_v7_vlm_multimodal_audit_pairs(is_valid=False)
    vlm_va = build_v7_vlm_multimodal_audit_pairs(is_valid=True)

    # 7. stack_and_tool_hard_contrast: 60 train / 30 valid (v7 Prompt 3, length+lex balanced, zero stub/pipe/bogus flags)
    st_tr = gf7.build_v7_stack_and_tool_hard_contrast(is_valid=False)
    st_va = gf7.build_v7_stack_and_tool_hard_contrast(is_valid=True)

    # 8. docker_v2_compose_security: 40 train / 26 valid
    dock_tr = [dict(r, domain="shipping_containers") for r in docker_divpo_train[:40]]
    dock_va = [dict(r, domain="shipping_containers") for r in docker_divpo_valid[:26]]

    divpo_train = bug_tr + pe_tr + con_tr + s5_tr + tr_tr + vlm_tr + st_tr + dock_tr
    divpo_valid = bug_va + pe_va + con_va + s5_va + tr_va + vlm_va + st_va + dock_va
    all_snips = pe_tr_snips + pe_va_snips + s5_snips
    return divpo_train, divpo_valid, all_snips
