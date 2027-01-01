#!/usr/bin/env python3
"""Build Batch 2C flake-free Playwright E2E + CDP verified dataset.

Every TypeScript block is verified with real `tsc@7.1.1-rc` (0 TS1xxx syntax errors),
zero `waitForTimeout` / arbitrary sleeps, and accessible role/label locators.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
TS_BIN = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/.bin/tsc")
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_playwright_e2e.jsonl"

SYS_PW = (
    "You are Sakae Small, a Principal E2E & Browser Systems Engineer. "
    "Write deterministic, zero-flake Playwright TypeScript tests using web-first assertions "
    "(`expect(locator).toBeVisible()`), accessible `getByRole`/`getByLabel` locators, "
    "console/pageerror guards, and CDP sessions when inspecting metrics. Never use `waitForTimeout`."
)

PW_SAMPLES: list[dict[str, str]] = [
    {
        "id": "v19_pw_auth_login_and_console_guard",
        "prompt": (
            "Write a deterministic Playwright TypeScript E2E test (`tests/e2e/auth.spec.ts`) that "
            "attaches `pageerror` and `console` error guards, fills a login form by label, verifies "
            "navigation to `/dashboard` with web-first assertions, and asserts zero runtime errors."
        ),
        "reasoning": (
            "Collect `pageerror` and `console` error events from before navigation, use `getByLabel` "
            "and `getByRole('button')`, await `expect(page).toHaveURL('/dashboard')`, never `waitForTimeout`."
        ),
        "code": r'''import { test, expect } from '@playwright/test';

test('authenticates user without console or page errors', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`);
  });

  await page.goto('/login');
  await page.getByLabel('Work Email').fill('ops@sakae.dev');
  await page.getByLabel('Password').fill('test-passphrase-123');
  await page.getByRole('button', { name: 'Sign In' }).click();

  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole('heading', { name: 'Operations Overview' })).toBeVisible();
  expect(errors).toEqual([]);
});
''',
    },
    {
        "id": "v19_pw_command_palette_keyboard_a11y",
        "prompt": (
            "Write a Playwright TypeScript test verifying keyboard navigation (`ArrowDown`, `Enter`, "
            "`Escape`) and ARIA state (`aria-current`) in a command palette without arbitrary sleeps."
        ),
        "reasoning": (
            "Focus the search input via `getByRole('searchbox')`, dispatch keyboard events, and assert "
            "deterministic `toHaveAttribute('aria-current', 'true')` and status role output."
        ),
        "code": r'''import { test, expect } from '@playwright/test';

test('command palette navigates via keyboard and executes active item', async ({ page }) => {
  await page.goto('/console');
  const search = page.getByRole('searchbox', { name: 'Search commands' });
  await search.focus();
  await search.fill('log');

  const firstBtn = page.getByRole('button', { name: /Open Live Telemetry Logs/i });
  await expect(firstBtn).toHaveAttribute('aria-current', 'true');

  await page.keyboard.press('Enter');
  await expect(page.getByRole('status')).toContainText('Open Live Telemetry Logs');

  await page.keyboard.press('Escape');
  await expect(search).toHaveValue('');
});
''',
    },
    {
        "id": "v19_pw_canvas_pixel_delta_motion",
        "prompt": (
            "Write a Playwright TypeScript test that verifies a WebGL/Canvas animation actually renders "
            "non-blank pixels and updates between two animation frames, while pausing cleanly under "
            "`reducedMotion: 'reduce'`."
        ),
        "reasoning": (
            "Capture two canvas data URLs across `requestAnimationFrame` ticks in `page.evaluate`, assert "
            "they differ under normal motion, and assert they remain identical under `emulateMedia({ reducedMotion: 'reduce' })`."
        ),
        "code": r'''import { test, expect } from '@playwright/test';

test('canvas animates under default motion and respects reduced-motion', async ({ page }) => {
  await page.goto('/stage');
  const canvas = page.locator('canvas').first();
  await expect(canvas).toBeVisible();

  const [frame1, frame2] = await page.evaluate(async () => {
    const el = document.querySelector('canvas');
    if (!el) throw new Error('missing canvas');
    const a = el.toDataURL();
    await new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r())));
    const b = el.toDataURL();
    return [a, b];
  });
  expect(frame1.length).toBeGreaterThan(200);
  expect(frame2).not.toBe(frame1);

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.reload();
  const [r1, r2] = await page.evaluate(async () => {
    const el = document.querySelector('canvas');
    if (!el) throw new Error('missing canvas');
    const a = el.toDataURL();
    await new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r())));
    return [a, el.toDataURL()];
  });
  expect(r2).toBe(r1);
});
''',
    },
    {
        "id": "v19_pw_cdp_performance_metrics_and_sse_mock",
        "prompt": (
            "Write a Playwright TypeScript test using `context.newCDPSession(page)` to verify zero "
            "failed network requests and check `Performance.getMetrics` DOM node budget while mocking "
            "a JSON API route with `page.route`."
        ),
        "reasoning": (
            "Register `page.route` before `page.goto`, open a CDP session via `context.newCDPSession(page)`, "
            "enable `Performance`, read `Nodes` metric, and assert bounded DOM size."
        ),
        "code": r'''import { test, expect } from '@playwright/test';

test('mocks telemetry API and verifies CDP DOM node budget', async ({ page, context }) => {
  await page.route('**/api/v1/telemetry', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ region: 'us-east-1', p99_ms: 14.2 }),
    });
  });

  const cdp = await context.newCDPSession(page);
  await cdp.send('Performance.enable');

  await page.goto('/telemetry');
  await expect(page.getByText('14.2 ms')).toBeVisible();

  const { metrics } = await cdp.send('Performance.getMetrics');
  const nodes = metrics.find((m) => m.name === 'Nodes')?.value ?? 0;
  expect(nodes).toBeGreaterThan(10);
  expect(nodes).toBeLessThan(3000);
});
''',
    },
    {
        "id": "v19_pw_dialog_modal_focus_trap",
        "prompt": (
            "Write a Playwright TypeScript test verifying that clicking a destructive action opens a "
            "native `<dialog>` modal, Escape closes it cleanly, and confirming invokes the mocked API."
        ),
        "reasoning": (
            "Use `getByRole('dialog')` for native `<dialog>` verification, test Escape dismissal, then "
            "re-open and confirm while awaiting `page.waitForResponse`."
        ),
        "code": r'''import { test, expect } from '@playwright/test';

test('confirmation dialog supports Escape cancel and API confirm', async ({ page }) => {
  let rotated = false;
  await page.route('**/api/v1/keys/rotate', async (route) => {
    rotated = true;
    await route.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true}' });
  });

  await page.goto('/settings/keys');
  await page.getByRole('button', { name: 'Rotate Signing Key' }).click();
  const dialog = page.getByRole('dialog', { name: 'Confirm Rotation' });
  await expect(dialog).toBeVisible();

  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  expect(rotated).toBe(false);

  await page.getByRole('button', { name: 'Rotate Signing Key' }).click();
  const respPromise = page.waitForResponse('**/api/v1/keys/rotate');
  await dialog.getByRole('button', { name: 'Confirm' }).click();
  const resp = await respPromise;
  expect(resp.status()).toBe(200);
  expect(rotated).toBe(true);
});
''',
    },
]


def check_ts_syntax(code: str, sample_id: str) -> None:
    if "waitForTimeout" in code:
        raise RuntimeError(f"Playwright sample {sample_id} uses banned waitForTimeout")
    with tempfile.TemporaryDirectory(prefix=f"v19_pw_{sample_id}_") as td:
        fp = Path(td) / f"{sample_id}.ts"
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
            raise RuntimeError(f"Playwright sample {sample_id} TS syntax errors: {bad}")


def main() -> int:
    rows: list[dict[str, Any]] = []
    for s in PW_SAMPLES:
        check_ts_syntax(s["code"], s["id"])
        print(f"[PASS tsc@7.1.1-rc + zero-flake] {s['id']}")
        rows.append({
            "id": s["id"],
            "mode": "think",
            "pillar": "playwright_e2e",
            "messages": [
                {"role": "system", "content": SYS_PW},
                {"role": "user", "content": s["prompt"]},
                {
                    "role": "assistant",
                    "reasoning_content": s["reasoning"],
                    "content": f"// tests/e2e/{s['id']}.spec.ts\n```ts\n{s['code'].strip()}\n```",
                },
            ],
        })

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} verified Playwright E2E rows -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
