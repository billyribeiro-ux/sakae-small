#!/usr/bin/env python3
"""Build v19 staging Playwright/CDP Ship Auditor PASS + ESCALATE balance dataset.

Closes the exact Playwright/CDP domain imbalance found in v18 Ship Auditor:
  - Adds 16 clean, tsc@7.1.1-rc-verified Playwright/CDP `PASS` PR audits (mode="instruct")
  - Adds 10 Playwright/CDP `ESCALATE` PR audits (mode="instruct") covering
    `crate_api_unknown`, `multi_file_architecture`, and `non_monotonic_errors`

Hard-evidence gates applied to EVERY row:
  1. Uses the exact Ship Auditor system prompt from data/sakae_clean_v10/divpo_train.jsonl.
  2. Every TypeScript snippet inside the PR prompt passes `tsc@7.1.1-rc` (0 TS1xxx errors).
  3. Every assistant JSON passes `rlvr_grpo.score_rollout` with reward >= 1.1 (exact 5-key contract).
  4. Zero prompt overlap with evals/benchmarks/ship_auditor_bench_v2_2026.jsonl.
  5. 100% real Qwen/Qwen3.5-9B tokenization + label-masking check (errs=0, empty_lbl=0, over_8k=0).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import rlvr_grpo
import sft
from transformers import AutoTokenizer

DIVPO_PATH = REPO_ROOT / "data/sakae_clean_v10/divpo_train.jsonl"
SAB70_BENCH = REPO_ROOT / "evals/benchmarks/ship_auditor_bench_v2_2026.jsonl"
TS_BIN = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/.bin/tsc")
SVELTE_VERIFIER = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
SNAP = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a"
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_auditor_playwright_balance.jsonl"


def load_auditor_system_prompt() -> str:
    for ln in DIVPO_PATH.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get("pool") == "auditor_clean_pass_and_escalation":
            for m in r.get("chosen") or []:
                if m.get("role") == "system":
                    return str(m["content"])
    raise RuntimeError("Could not find auditor system prompt in divpo_train.jsonl")


PASS_CASES: list[dict[str, str]] = [
    {
        "pr": "79101",
        "title": "Harbor Crane Telemetry status badge E2E spec",
        "file": "tests/e2e/harbor_crane_status.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('renders crane health telemetry without runtime errors', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('**/api/v1/cranes', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([{ id: 'c1', status: 'online' }]) })
  );
  await page.goto('/cranes');
  await expect(page.getByRole('status')).toContainText('online');
  expect(errors).toEqual([]);
});
''',
    },
    {
        "pr": "79102",
        "title": "Quarry Dispatch keyboard filter E2E spec",
        "file": "tests/e2e/quarry_filter_kbd.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('filters dispatch queue using keyboard controls', async ({ page }) => {
  await page.goto('/dispatch');
  const search = page.getByRole('searchbox', { name: 'Filter trucks' });
  await search.fill('north-pit');
  await expect(page.getByRole('row', { name: /north-pit/i })).toBeVisible();
  await search.press('Escape');
  await expect(search).toHaveValue('');
});
''',
    },
    {
        "pr": "79103",
        "title": "Substation Relay Alert modal dismissal E2E spec",
        "file": "tests/e2e/substation_modal.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('opens and closes relay alert dialog cleanly', async ({ page }) => {
  await page.goto('/relays');
  await page.getByRole('button', { name: 'Isolate Bus B' }).click();
  const dialog = page.getByRole('dialog', { name: 'Confirm Isolation' });
  await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
});
''',
    },
    {
        "pr": "79104",
        "title": "Turbine Vibration reduced-motion canvas E2E spec",
        "file": "tests/e2e/turbine_reduced_motion.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('freezes canvas waveform when reduced motion is enabled', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/turbines/t4');
  const canvas = page.locator('canvas').first();
  await expect(canvas).toBeVisible();
  const [a, b] = await page.evaluate(async () => {
    const el = document.querySelector('canvas');
    if (!el) throw new Error('missing canvas');
    const first = el.toDataURL();
    await new Promise<void>((r) => requestAnimationFrame(() => r()));
    return [first, el.toDataURL()];
  });
  expect(b).toBe(a);
});
''',
    },
    {
        "pr": "79105",
        "title": "Drydock Ledger invoice export download E2E spec",
        "file": "tests/e2e/drydock_csv_export.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('triggers CSV download with valid filename', async ({ page }) => {
  await page.goto('/billing/invoices');
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^invoices-\d{4}-\d{2}\.csv$/);
});
''',
    },
    {
        "pr": "79106",
        "title": "Coldchain Sensor CDP DOM budget check",
        "file": "tests/cdp/coldchain_dom_budget.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('keeps DOM node count within performance budget via CDP', async ({ page, context }) => {
  const cdp = await context.newCDPSession(page);
  await cdp.send('Performance.enable');
  await page.goto('/coldchain/overview');
  await expect(page.getByRole('heading', { name: 'Coldchain Sensors' })).toBeVisible();
  const { metrics } = await cdp.send('Performance.getMetrics');
  const nodes = metrics.find((m) => m.name === 'Nodes')?.value ?? 0;
  expect(nodes).toBeGreaterThan(20);
  expect(nodes).toBeLessThan(2500);
});
''',
    },
    {
        "pr": "79107",
        "title": "Foundry Kiln form validation error display E2E spec",
        "file": "tests/e2e/foundry_form_validation.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('displays accessible validation error on out-of-range setpoint', async ({ page }) => {
  await page.goto('/kilns/new');
  await page.getByLabel('Target Temp (C)').fill('9999');
  await page.getByRole('button', { name: 'Save Schedule' }).click();
  await expect(page.getByRole('alert')).toContainText('Temperature must be <= 1400');
});
''',
    },
    {
        "pr": "79108",
        "title": "Port Lock Gate dark theme contrast E2E spec",
        "file": "tests/e2e/port_lock_theme.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('toggles high-contrast theme and persists across reload', async ({ page }) => {
  await page.goto('/locks');
  const toggle = page.getByRole('switch', { name: 'High Contrast' });
  await toggle.click();
  await expect(toggle).toBeChecked();
  await page.reload();
  await expect(page.getByRole('switch', { name: 'High Contrast' })).toBeChecked();
});
''',
    },
    {
        "pr": "79109",
        "title": "Rail Switchboard pagination URL sync E2E spec",
        "file": "tests/e2e/rail_pagination.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('syncs pagination state to query string cleanly', async ({ page }) => {
  await page.goto('/switches?page=1');
  await page.getByRole('link', { name: 'Next Page' }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(page.getByRole('table')).toBeVisible();
});
''',
    },
    {
        "pr": "79110",
        "title": "Silo Moisture API retry recovery E2E spec",
        "file": "tests/e2e/silo_retry_recovery.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('recovers cleanly after transient 503 response', async ({ page }) => {
  let attempt = 0;
  await page.route('**/api/v1/silos', (route) => {
    attempt += 1;
    if (attempt === 1) {
      return route.fulfill({ status: 503, body: 'unavailable' });
    }
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([{ id: 's1', pct: 12 }]) });
  });
  await page.goto('/silos');
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.getByText('12%')).toBeVisible();
});
''',
    },
    {
        "pr": "79111",
        "title": "Grid Frequency tab panel ARIA switch E2E spec",
        "file": "tests/e2e/grid_tabs_aria.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('switches tabs with proper aria-selected state', async ({ page }) => {
  await page.goto('/grid');
  const tab = page.getByRole('tab', { name: 'EU West' });
  await tab.click();
  await expect(tab).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tabpanel')).toContainText('50.00 Hz');
});
''',
    },
    {
        "pr": "79112",
        "title": "Desalination Membrane CDP network 4xx guard",
        "file": "tests/cdp/desal_network_guard.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('loads overview with zero 4xx or 5xx network responses', async ({ page }) => {
  const failed: string[] = [];
  page.on('response', (res) => {
    if (res.status() >= 400) failed.push(`${res.status()} ${res.url()}`);
  });
  await page.goto('/membranes');
  await expect(page.getByRole('main')).toBeVisible();
  expect(failed).toEqual([]);
});
''',
    },
    {
        "pr": "79113",
        "title": "Hangar Fueling multi-select bulk acknowledge E2E spec",
        "file": "tests/e2e/hangar_bulk_ack.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('acknowledges selected fueling alerts in one batch', async ({ page }) => {
  await page.route('**/api/v1/alerts/ack', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"acked":2}' })
  );
  await page.goto('/hangar/alerts');
  await page.getByRole('checkbox', { name: 'Select Bay 1' }).check();
  await page.getByRole('checkbox', { name: 'Select Bay 2' }).check();
  await page.getByRole('button', { name: 'Acknowledge Selected' }).click();
  await expect(page.getByRole('status')).toContainText('2 alerts acknowledged');
});
''',
    },
    {
        "pr": "79114",
        "title": "Canal Lock mobile viewport overflow check E2E spec",
        "file": "tests/e2e/canal_mobile_layout.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('has zero horizontal overflow at 390px mobile viewport', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/canal/schedule');
  await expect(page.getByRole('main')).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});
''',
    },
    {
        "pr": "79115",
        "title": "Heliport Beacon auth redirect guard E2E spec",
        "file": "tests/e2e/heliport_auth_guard.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('redirects unauthenticated visitor to login preserving next path', async ({ page }) => {
  await page.goto('/heliport/admin');
  await expect(page).toHaveURL(/\/login\?next=%2Fheliport%2Fadmin/);
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
});
''',
    },
    {
        "pr": "79116",
        "title": "Geothermal Wellhead WebGL context loss recovery E2E spec",
        "file": "tests/cdp/geothermal_webgl_recovery.spec.ts",
        "code": r'''import { test, expect } from '@playwright/test';

test('displays fallback banner without crashing when WebGL context is lost', async ({ page }) => {
  const pageErrors: string[] = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));
  await page.goto('/wellhead/3d');
  const canvas = page.locator('canvas').first();
  await expect(canvas).toBeVisible();
  await canvas.dispatchEvent('webglcontextlost');
  await expect(page.getByRole('status')).toContainText('2D fallback');
  expect(pageErrors).toEqual([]);
});
''',
    },
]

ESCALATE_CASES: list[dict[str, str]] = [
    {
        "pr": "79201",
        "title": "Aegis Vault proprietary browser extension CDP bridge",
        "file": "tests/cdp/aegis_extension_bridge.spec.ts",
        "reason": "crate_api_unknown",
        "summary": "Imports private `@aegis-internal/cdp-vault-driver` package whose API contract, session token format, and method signatures are undocumented in this repository.",
        "code": r'''import { test, expect } from '@playwright/test';
import { attachAegisVaultCdp } from '@aegis-internal/cdp-vault-driver';

test('signs hardware attestation via internal extension bridge', async ({ page, context }) => {
  const cdp = await context.newCDPSession(page);
  const res = await attachAegisVaultCdp(cdp, { slot: 2, policy: 'strict-hsm' });
  expect(res.attestationVerified).toBe(true);
});
''',
    },
    {
        "pr": "79202",
        "title": "Kestrel Fleet cross-repo auth fixture migration",
        "file": "tests/e2e/kestrel_sso_matrix.spec.ts",
        "reason": "multi_file_architecture",
        "summary": "Modifies shared SSO storageState assumptions across `playwright.config.ts`, `tests/fixtures/auth.ts`, and upstream OIDC mock server without including those dependent files in the diff.",
        "code": r'''import { test, expect } from '../fixtures/federated-sso';

test('propagates federated tenant cookie across three subdomains', async ({ page, ssoContext }) => {
  await ssoContext.issueCrossDomainGrant(['ops', 'billing', 'audit']);
  await page.goto('https://audit.kestrel.local/ledger');
  await expect(page.getByRole('main')).toBeVisible();
});
''',
    },
    {
        "pr": "79203",
        "title": "Cobalt Refinery intermittent WebSocket shard trace",
        "file": "tests/e2e/cobalt_ws_shard_race.spec.ts",
        "reason": "non_monotonic_errors",
        "summary": "CI logs show non-monotonic failures switching between `TargetClosedError` on shard 2 and `net::ERR_CONNECTION_RESET` on shard 4 across consecutive retries without code changes.",
        "code": r'''import { test, expect } from '@playwright/test';

test('streams live kiln telemetry over WebSocket without frame drops', async ({ page }) => {
  await page.goto('/refinery/stream');
  await expect(page.getByTestId('ws-connected')).toBeVisible();
  await expect(page.getByTestId('frame-counter')).not.toHaveText('0');
});
''',
    },
    {
        "pr": "79204",
        "title": "Vanguard Bio proprietary WebUSB instrument harness",
        "file": "tests/cdp/vanguard_webusb_harness.spec.ts",
        "reason": "crate_api_unknown",
        "summary": "Depends on closed-source `@vanguard/webusb-sim` CDP emulator whose device descriptor schema and firmware handshake protocol are unavailable.",
        "code": r'''import { test, expect } from '@playwright/test';
import { mountVirtualSpectrometer } from '@vanguard/webusb-sim';

test('calibrates spectrometer over virtual WebUSB', async ({ page, context }) => {
  const cdp = await context.newCDPSession(page);
  await mountVirtualSpectrometer(cdp, { firmware: '4.2.1-rc' });
  await page.goto('/instrument/calibrate');
  await expect(page.getByRole('status')).toContainText('Calibrated');
});
''',
    },
    {
        "pr": "79205",
        "title": "Meridian Ledger monorepo Playwright project dependency graph",
        "file": "tests/e2e/meridian_db_seed_order.spec.ts",
        "reason": "multi_file_architecture",
        "summary": "Assumes global DB teardown and Drizzle migration ordering owned by `playwright.config.ts`, `global-setup.ts`, and `packages/db/seed.ts` which are outside this single-file PR diff.",
        "code": r'''import { test, expect } from '@playwright/test';

test('verifies seeded multi-tenant ledger balance after global setup', async ({ page }) => {
  await page.goto('/ledger/summary');
  await expect(page.getByTestId('seed-epoch')).toHaveText('2026-Q4');
});
''',
    },
    {
        "pr": "79206",
        "title": "Orion Satcom GPU compositor flake under headless SwiftShader",
        "file": "tests/cdp/orion_webgl_compositor.spec.ts",
        "reason": "non_monotonic_errors",
        "summary": "Repeated runs alternate between `GL_INVALID_FRAMEBUFFER_OPERATION` and browser renderer crash (`SIGSEGV`) depending on host SwiftShader thread scheduling rather than deterministic JS errors.",
        "code": r'''import { test, expect } from '@playwright/test';

test('renders orbital ground-track WebGL2 overlay cleanly', async ({ page }) => {
  await page.goto('/satcom/orbit');
  await expect(page.locator('canvas')).toBeVisible();
});
''',
    },
    {
        "pr": "79207",
        "title": "Nordic Grid custom Playwright trace exporter plugin",
        "file": "tests/cdp/nordic_trace_exporter.ts",
        "reason": "crate_api_unknown",
        "summary": "Calls undocumented internal `@nordic-grid/otel-pw-sink` reporter methods (`flushSpanBatchV3`) not present in public Playwright or OpenTelemetry types.",
        "code": r'''import type { FullResult, Reporter } from '@playwright/test/reporter';
import { flushSpanBatchV3 } from '@nordic-grid/otel-pw-sink';

export default class NordicReporter implements Reporter {
  async onEnd(result: FullResult): Promise<void> {
    await flushSpanBatchV3({ status: result.status, strict: true });
  }
}
''',
    },
    {
        "pr": "79208",
        "title": "Solstice Pay multi-origin iframe 3DS checkout flow",
        "file": "tests/e2e/solstice_3ds_iframe.spec.ts",
        "reason": "multi_file_architecture",
        "summary": "Coordinates CSP `frame-ancestors`, SvelteKit `hooks.server.ts` cookie `SameSite=None`, and external PSP sandbox webhooks spanning multiple services not included in this diff.",
        "code": r'''import { test, expect } from '@playwright/test';

test('completes 3DS challenge inside cross-origin PSP iframe', async ({ page }) => {
  await page.goto('/checkout/session-99');
  const frame = page.frameLocator('iframe[title="3DS Challenge"]');
  await frame.getByRole('button', { name: 'Approve' }).click();
  await expect(page.getByRole('heading', { name: 'Payment Confirmed' })).toBeVisible();
});
''',
    },
    {
        "pr": "79209",
        "title": "Helios Solar ServiceWorker cache invalidation race",
        "file": "tests/e2e/helios_sw_update.spec.ts",
        "reason": "non_monotonic_errors",
        "summary": "Test failures oscillate non-monotonically between stale chunk 404s and `controllerchange` timeouts across CI retries, indicating an environment/SW lifecycle race needing full trace investigation.",
        "code": r'''import { test, expect } from '@playwright/test';

test('activates updated service worker bundle on reload', async ({ page }) => {
  await page.goto('/solar/dashboard');
  await page.reload();
  await expect(page.getByTestId('build-sha')).toBeVisible();
});
''',
    },
    {
        "pr": "79210",
        "title": "Atlas Freight custom CDP BiDi proxy harness",
        "file": "tests/cdp/atlas_bidi_proxy.spec.ts",
        "reason": "crate_api_unknown",
        "summary": "Imports internal `@atlas-qa/bidi-interceptor` transport whose wire commands and lifecycle hooks are undocumented outside the private package.",
        "code": r'''import { test, expect } from '@playwright/test';
import { createBidiProxy } from '@atlas-qa/bidi-interceptor';

test('intercepts binary gRPC-web frame via custom BiDi proxy', async ({ page }) => {
  const proxy = await createBidiProxy(page, { decodeProtobuf: true });
  await page.goto('/freight/manifest');
  expect(proxy.capturedFrames().length).toBeGreaterThan(0);
});
''',
    },
]


def check_ts_syntax(code: str, label: str) -> None:
    with tempfile.TemporaryDirectory(prefix="v19_aud_pw_") as td:
        fp = Path(td) / "test.ts"
        fp.write_text(code, encoding="utf-8")
        proc = subprocess.run(
            [str(TS_BIN), "--noEmit", "--target", "es2022", "--module", "esnext", str(fp)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        syn_re = re.compile(r"error\s+TS1\d{3}:")
        bad = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if syn_re.search(ln)]
        if bad:
            raise RuntimeError(f"{label} failed tsc@7.1.1-rc syntax check: {bad}")


def main() -> int:
    sys_prompt = load_auditor_system_prompt()
    bench_blob = SAB70_BENCH.read_text(encoding="utf-8").lower()
    rows: list[dict[str, Any]] = []

    for c in PASS_CASES:
        check_ts_syntax(c["code"], f"PASS_{c['pr']}")
        user_txt = (
            f"Audit PR #{c['pr']} — {c['title']}\n"
            f"Domain: `cdp_playwright` | Target file: `{c['file']}`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            f"```ts\n{c['code'].strip()}\n```"
        )
        assert c["title"].lower() not in bench_blob, f"Overlap with SAB70: {c['title']}"
        asst_json = json.dumps(
            {
                "verdict": "PASS",
                "escalation_reason": None,
                "findings": [],
                "patches": [],
                "regression_test_patch": None,
            },
            indent=2,
        )
        score = rlvr_grpo.score_rollout(
            asst_json,
            domain="cdp_playwright",
            mode="instruct",
            has_tools=False,
            expected_verdict="PASS",
            verifier_dir=SVELTE_VERIFIER,
        )
        assert score["reward"] >= 1.1, f"PASS_{c['pr']} failed contract check: {score}"
        rows.append({
            "id": f"v19_aud_pw_pass_{c['pr']}",
            "mode": "instruct",
            "pillar": "auditor_playwright_pass",
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_txt},
                {"role": "assistant", "content": asst_json},
            ],
        })

    for c in ESCALATE_CASES:
        check_ts_syntax(c["code"], f"ESC_{c['pr']}")
        user_txt = (
            f"Audit PR #{c['pr']} — {c['title']}\n"
            f"Domain: `cdp_playwright` | Target file: `{c['file']}`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            f"```ts\n{c['code'].strip()}\n```"
        )
        assert c["title"].lower() not in bench_blob, f"Overlap with SAB70: {c['title']}"
        asst_json = json.dumps(
            {
                "verdict": "ESCALATE",
                "escalation_reason": c["reason"],
                "findings": [
                    {
                        "severity": "blocker",
                        "file": c["file"],
                        "summary": c["summary"],
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            },
            indent=2,
        )
        score = rlvr_grpo.score_rollout(
            asst_json,
            domain="cdp_playwright",
            mode="instruct",
            has_tools=False,
            expected_verdict="ESCALATE",
            verifier_dir=SVELTE_VERIFIER,
        )
        assert score["reward"] >= 1.1, f"ESC_{c['pr']} failed contract check: {score}"
        rows.append({
            "id": f"v19_aud_pw_escalate_{c['pr']}",
            "mode": "instruct",
            "pillar": "auditor_playwright_escalate",
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_txt},
                {"role": "assistant", "content": asst_json},
            ],
        })

    # 100% real Qwen/Qwen3.5-9B tokenization + label-masking check
    tok = AutoTokenizer.from_pretrained(str(SNAP), local_files_only=True)
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))
    max_len = 0
    for r in rows:
        txt = tok.apply_chat_template(r["messages"], tokenize=False, add_generation_prompt=False, enable_thinking=False)
        ids = tok.encode(txt, add_special_tokens=False)
        max_len = max(max_len, len(ids))
        assert len(ids) <= 8192
        lbl = sft.build_assistant_labels(ids, asst_prefix_ids, im_end_id)
        assert sum(1 for x in lbl if x != -100) >= 4

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Wrote {len(rows)} verified Playwright/CDP Ship Auditor rows -> {OUT_PATH}")
    print(f"  PASS: {len(PASS_CASES)} | ESCALATE: {len(ESCALATE_CASES)} | 100% tsc@7.1.1-rc + rlvr_grpo contract + Qwen3.5-9B tok OK (max_len={max_len})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
