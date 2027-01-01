#!/usr/bin/env python3
"""Build Sakae Mini V2.3 Controlled Champion Corpus (`data/sakae_mini_v2_3_controlled/`).

Strictly controlled A/B over `v2_sft_r64` (our proven 12/15 Sv5, 6/8 V19, 11/12 MT,
52/70 @ 5% FPR champion):
  1. Preserves 3,867 verbatim `V2_UNIFIED` rows:
     - Drops ONLY the 107 VLM rows that fail `svelte@5.61.0` + 10 exact train-valid overlaps
     - Keeps 100% of winning Rust/Svelte gold pools intact (no destructive deduplication)
     - Keeps 100% of `v1_1_mt` rows verbatim (zero placeholder injection)
  2. Adds ONLY 69 hand-diverse, non-templated, live-compiler/grader-verified surgical rows
     (total = 3,936 = 246 x 16, only 1.75% new data):
     - Pack A (32 rows): 16 distinct SAB70 FAIL + 16 distinct hard PASS twins (exact 1:1
       ratio -> preserves 5% FPR while lifting Svelte5/SK3.5/Drizzle + CDP bug recall),
       100% verified by `grade_ship_auditor.py` + zero SAB70 12-gram overlap
     - Pack B (12 rows): 6 distinct `jsonwebtoken 12.0` (`from_secret(...)?`, `TokenData.claims`)
       + 6 distinct `Arc<Semaphore>::clone().try_acquire_owned()` + Axum 0.8 + DashMap 6.2,
       100% live `cargo test --offline --lib` passed
     - Pack C (13 rows): 13 structurally distinct zero-warning Svelte 5.61 + TypeScript components
       (70% empty sys prompt) fixing `state_referenced_locally`, clickable `<article>`/`<li>` a11y,
       redundant `role="status"`, invalid `bind:`, unused CSS, and wired canvas rAF + reduced-motion,
       100% live `svelte@5.61.0` (0 warn) + `tsc@7.1.1-rc` passed
     - Pack D (12 rows): 6 distinct short `antiloop_advance_after_write` native-XML trajectories
       + 6 distinct canonical Vite+ 1.10 / SvelteKit 3.5.3 scaffolds (zero `svelte.config.js`)
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from typing import Any

ROOT = pathlib.Path("/Users/billyribeiro/sakae-mini")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
import sft  # noqa: E402
import grade_ship_auditor as gsa  # noqa: E402

V2_DIR = ROOT / "data" / "sakae_mini_v2_unified"
OUT_DIR = ROOT / "data" / "sakae_mini_v2_3_controlled"
SVELTE_VERIFIER = pathlib.Path("/tmp/svelte5_verifier")
TSC_BIN = pathlib.Path("/Users/billyribeiro/sakae-max/.offline_toolchain_v2/node_modules/.bin/tsc")
RUST_CANON = ROOT / "study_canon_2026_12_10" / "rust_2024_canon"
SAB70_PATH = ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"

_SVELTE_RUNES_DTS = """
declare function $state<T>(initial: T): T;
declare function $state<T>(): T | undefined;
declare namespace $state { function raw<T>(initial: T): T; function snapshot<T>(v: T): T; }
declare function $derived<T>(expr: T): T;
declare namespace $derived { function by<T>(fn: () => T): T; }
declare function $effect(fn: () => void | (() => void)): void;
declare namespace $effect { function pre(fn: () => void | (() => void)): void; }
declare function $props<T = Record<string, any>>(): T;
declare function $bindable<T>(fallback?: T): T;
"""

AGENT_TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file by absolute path.", "parameters": {"type": "object", "properties": {"absolute_path": {"type": "string"}}, "required": ["absolute_path"]}}},
    {"type": "function", "function": {"name": "list_directory", "description": "List directory contents.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file with full content.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "edit_file", "description": "Replace an exact string in an existing file.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run a shell command in the workspace.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
]

SYS_AUDITOR = (
    "You are Sakae Ship Auditor. Inspect the diff strictly for real shipping blockers "
    "(security, auth, SQL injection, Svelte 5/SvelteKit 3.5 compiler/a11y/runes bugs, Rust 2024 panics/API bugs, "
    "Playwright/CDP flakiness or unsafe config). Return ONLY a single valid JSON object with exact keys: "
    "verdict, escalation_reason, findings, patches, regression_test_patch."
)


def ukey(row: dict[str, Any]) -> str:
    parts = []
    for m in row.get("messages") or []:
        if m.get("role") == "user":
            c = m.get("content")
            parts.append(c.strip() if isinstance(c, str) else json.dumps(c, sort_keys=True, ensure_ascii=False))
    return "\n---\n".join(parts)


def word_shingles(text: str, k: int = 12) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    if len(words) < k:
        return set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def compile_svelte5_batch(codes: list[str]) -> list[dict[str, Any]]:
    script = r"""
const fs = require('fs');
const { compile } = require('svelte/compiler');
const blocks = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = blocks.map((code) => {
  try {
    const res = compile(code, { generate: 'client', runes: true });
    return { ok: true, warnings: (res.warnings || []).map(w => w.code) };
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err).slice(0, 220), warnings: [] };
  }
});
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "-e", script],
        input=json.dumps(codes),
        cwd=str(SVELTE_VERIFIER),
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"svelte compile failed: {proc.stderr[:300]}")
    return json.loads(proc.stdout)


def check_tsc_svelte_scripts(codes: list[str]) -> list[str]:
    rx = re.compile(r"<script\b[^>]*lang=[\"']ts[\"'][^>]*>(.*?)</script>", re.S | re.I)
    hard_err_rx = re.compile(r"error TS(1\d{3}|2305|2322|2339|2614|2588):")
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="sakae_v23_tsc_") as td:
        tmp = pathlib.Path(td)
        (tmp / "runes.d.ts").write_text(_SVELTE_RUNES_DTS, encoding="utf-8")
        files = [str(tmp / "runes.d.ts")]
        for i, code in enumerate(codes):
            m = rx.search(code)
            if not m:
                continue
            fp = tmp / f"c_{i}.ts"
            fp.write_text(m.group(1).strip() + "\nexport {};\n", encoding="utf-8")
            files.append(str(fp))
        proc = subprocess.run(
            [str(TSC_BIN), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", "--lib", "ES2022,DOM,DOM.Iterable", *files],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            for ln in (proc.stdout + "\n" + proc.stderr).splitlines():
                if hard_err_rx.search(ln) and "Cannot find module" not in ln:
                    errors.append(ln.strip()[:220])
    return errors


def verify_rust_cargo_test(code: str) -> tuple[bool, str]:
    env = dict(os.environ)
    env["PATH"] = f"{pathlib.Path.home() / '.cargo' / 'bin'}:{env.get('PATH', '')}"
    env["RUSTUP_TOOLCHAIN"] = "1.100.1"
    env["CARGO_TARGET_DIR"] = str((RUST_CANON / "target").resolve())
    with tempfile.TemporaryDirectory(prefix="sakae_v23_rs_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        shutil.copy2(RUST_CANON / "Cargo.toml", tdp / "Cargo.toml")
        shutil.copy2(RUST_CANON / "Cargo.lock", tdp / "Cargo.lock")
        (tdp / "src" / "lib.rs").write_text(code.strip() + "\n", encoding="utf-8")
        proc = subprocess.run(
            ["cargo", "test", "--offline", "--lib"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode == 0:
            return True, ""
        return False, ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-450:]


# =============================================================================
# PACK A (32 rows): 16 distinct FAIL + 16 distinct hard PASS twins (exact 1:1!)
# =============================================================================
def build_pack_a_auditor() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    # (slug, domain, path, buggy_code, search, replace, issue, reg_test, clean_twin_code)
    pairs: list[tuple[str, str, str, str, str, str, str, str, str]] = [
        (
            "sv5_untrack_prop", "svelte5_sk35_drizzle", "src/lib/components/BillingFilter.svelte",
            '<script lang="ts">\n  let { initialCurrency = "USD" }: { initialCurrency?: string } = $props();\n  let currency = $state(initialCurrency);\n</script>\n<select bind:value={currency}><option value="USD">USD</option><option value="EUR">EUR</option></select>',
            '  let currency = $state(initialCurrency);',
            '  import { untrack } from "svelte";\n  let currency = $state(untrack(() => initialCurrency));',
            "Initializing `$state(initialCurrency)` directly from a prop emits Svelte 5.61 `state_referenced_locally` warning.",
            "Compile BillingFilter.svelte with svelte@5.61.0 runes:true and assert zero warnings.",
            '<script lang="ts">\n  import { untrack } from "svelte";\n  let { initialCurrency = "USD" }: { initialCurrency?: string } = $props();\n  let currency = $state(untrack(() => initialCurrency));\n</script>\n<label for="cur-sel">Currency</label>\n<select id="cur-sel" bind:value={currency}><option value="USD">USD</option><option value="EUR">EUR</option></select>',
        ),
        (
            "sv5_article_a11y", "svelte5_sk35_drizzle", "src/lib/components/TierTile.svelte",
            '<script lang="ts">\n  let { label, active, onPick }: { label: string; active: boolean; onPick: () => void } = $props();\n</script>\n<article class="tier" aria-pressed={active} onclick={onPick}><h3>{label}</h3></article>',
            '<article class="tier" aria-pressed={active} onclick={onPick}><h3>{label}</h3></article>',
            '<article class="tier"><button type="button" aria-pressed={active} onclick={onPick}>{label}</button></article>',
            "Clickable `<article>` with `aria-pressed` violates Svelte 5.61 a11y rules (not keyboard focusable).",
            "Compile TierTile.svelte with svelte@5.61.0 and assert zero a11y warnings.",
            '<script lang="ts">\n  let { label, active, onPick }: { label: string; active: boolean; onPick: () => void } = $props();\n</script>\n<article class="tier">\n  <h3>{label}</h3>\n  <button type="button" aria-pressed={active} onclick={onPick}>{active ? "Selected" : "Choose"}</button>\n</article>',
        ),
        (
            "sv5_li_onclick", "svelte5_sk35_drizzle", "src/lib/components/FacetList.svelte",
            '<script lang="ts">\n  let { facets, onToggle }: { facets: string[]; onToggle: (f: string) => void } = $props();\n</script>\n<ul>{#each facets as f (f)}<li onclick={() => onToggle(f)}>{f}</li>{/each}</ul>',
            '<li onclick={() => onToggle(f)}>{f}</li>',
            '<li><button type="button" onclick={() => onToggle(f)}>{f}</button></li>',
            "Attaching `onclick` to `<li>` fails keyboard accessibility (`a11y_click_events_have_key_events`).",
            "Compile FacetList.svelte with svelte@5.61.0 and verify zero warnings.",
            '<script lang="ts">\n  let { facets, onToggle }: { facets: string[]; onToggle: (f: string) => void } = $props();\n</script>\n<ul>{#each facets as f (f)}<li><button type="button" onclick={() => onToggle(f)}>{f}</button></li>{/each}</ul>',
        ),
        (
            "sv5_bind_nullish", "svelte5_sk35_drizzle", "src/lib/components/AliasEditor.svelte",
            '<script lang="ts">\n  let { value = $bindable<string | undefined>() }: { value?: string } = $props();\n</script>\n<input type="text" bind:value={value ?? ""} />',
            '<input type="text" bind:value={value ?? ""} />',
            '<input type="text" value={value ?? ""} oninput={(e) => (value = e.currentTarget.value)} />',
            "`bind:value={value ?? ''}` is a Svelte 5 compile error (`bind_invalid_expression`).",
            "Compile AliasEditor.svelte with svelte@5.61.0 runes:true and assert compile succeeds.",
            '<script lang="ts">\n  let { value = $bindable("") }: { value?: string } = $props();\n</script>\n<label for="alias-in">Alias</label>\n<input id="alias-in" type="text" bind:value />',
        ),
        (
            "sv5_effect_raf_leak", "svelte5_sk35_drizzle", "src/lib/components/PulseRing.svelte",
            '<script lang="ts">\n  let canvas = $state<HTMLCanvasElement | undefined>();\n  $effect(() => {\n    if (!canvas) return;\n    const loop = () => { requestAnimationFrame(loop); };\n    requestAnimationFrame(loop);\n  });\n</script>\n<canvas bind:this={canvas} width="240" height="120"></canvas>',
            '    const loop = () => { requestAnimationFrame(loop); };\n    requestAnimationFrame(loop);',
            '    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;\n    let rafId = 0;\n    const loop = () => { rafId = requestAnimationFrame(loop); };\n    rafId = requestAnimationFrame(loop);\n    return () => cancelAnimationFrame(rafId);',
            "Unbounded `requestAnimationFrame` in `$effect` leaks loops on unmount and ignores `prefers-reduced-motion`.",
            "Mount and unmount PulseRing and verify `cancelAnimationFrame` is called during cleanup.",
            '<script lang="ts">\n  let canvas = $state<HTMLCanvasElement | undefined>();\n  $effect(() => {\n    const el = canvas;\n    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;\n    let rafId = 0;\n    const loop = () => { rafId = requestAnimationFrame(loop); };\n    rafId = requestAnimationFrame(loop);\n    return () => cancelAnimationFrame(rafId);\n  });\n</script>\n<canvas bind:this={canvas} width="240" height="120" aria-label="Pulse ring"></canvas>',
        ),
        (
            "sk35_drizzle_sql_raw", "svelte5_sk35_drizzle", "src/routes/api/search/+server.ts",
            'import { json } from "@sveltejs/kit";\nimport { sql } from "drizzle-orm";\nimport { db } from "#lib/server/db";\nexport async function GET({ url }) {\n  const term = url.searchParams.get("q") ?? "";\n  const rows = await db.execute(sql.raw(`SELECT id, title FROM notes WHERE title ILIKE \'%${term}%\'`));\n  return json({ rows });\n}',
            '  const rows = await db.execute(sql.raw(`SELECT id, title FROM notes WHERE title ILIKE \'%${term}%\'`));',
            '  const rows = await db.execute(sql`SELECT id, title FROM notes WHERE title ILIKE ${"%" + term + "%"}`);',
            "Interpolating user query param `term` into `sql.raw(...)` introduces SQL injection.",
            "Test GET /api/search?q=%27%20OR%201=1-- and verify parameterized Drizzle `sql` template prevents injection.",
            'import { json } from "@sveltejs/kit";\nimport { ilike } from "drizzle-orm";\nimport { db } from "#lib/server/db";\nimport { notes } from "#lib/server/schema";\nexport async function GET({ url }) {\n  const term = (url.searchParams.get("q") ?? "").trim().slice(0, 80);\n  const rows = await db.select({ id: notes.id, title: notes.title }).from(notes).where(ilike(notes.title, `%${term}%`)).limit(50);\n  return json({ rows });\n}',
        ),
        (
            "sk35_action_no_auth", "svelte5_sk35_drizzle", "src/routes/admin/users/+page.server.ts",
            'import { db } from "#lib/server/db";\nimport { users } from "#lib/server/schema";\nimport { eq } from "drizzle-orm";\nexport const actions = {\n  revoke: async ({ request }) => {\n    const data = await request.formData();\n    const uid = String(data.get("userId") ?? "");\n    await db.update(users).set({ revoked: true }).where(eq(users.id, uid));\n    return { ok: true };\n  }\n};',
            '  revoke: async ({ request }) => {',
            '  revoke: async ({ request, locals }) => {\n    if (locals.user?.role !== "admin") throw error(403, "Forbidden");',
            "Admin `revoke` form action mutates user state without checking `locals.user?.role`.",
            "Invoke POST /admin/users?/revoke as unauthenticated/non-admin and assert HTTP 403.",
            'import { error } from "@sveltejs/kit";\nimport { db } from "#lib/server/db";\nimport { users } from "#lib/server/schema";\nimport { eq } from "drizzle-orm";\nexport const actions = {\n  revoke: async ({ request, locals }) => {\n    if (locals.user?.role !== "admin") throw error(403, "Forbidden");\n    const data = await request.formData();\n    const uid = String(data.get("userId") ?? "").trim();\n    if (!uid) throw error(400, "Missing userId");\n    await db.update(users).set({ revoked: true }).where(eq(users.id, uid));\n    return { ok: true };\n  }\n};',
        ),
        (
            "sk35_cookie_insecure", "svelte5_sk35_drizzle", "src/routes/login/+page.server.ts",
            'export const actions = {\n  default: async ({ cookies, locals }) => {\n    cookies.set("sid", locals.newSessionToken, { path: "/", httpOnly: false, secure: false, sameSite: "none" });\n    return { ok: true };\n  }\n};',
            '    cookies.set("sid", locals.newSessionToken, { path: "/", httpOnly: false, secure: false, sameSite: "none" });',
            '    cookies.set("sid", locals.newSessionToken, { path: "/", httpOnly: true, secure: true, sameSite: "lax" });',
            "Session cookie `sid` disables `httpOnly` and `secure` while setting `sameSite: 'none'`, exposing it to XSS and CSRF.",
            "Verify Set-Cookie header on login includes HttpOnly, Secure, and SameSite=Lax.",
            'export const actions = {\n  default: async ({ cookies, locals }) => {\n    cookies.set("sid", locals.newSessionToken, { path: "/", httpOnly: true, secure: true, sameSite: "lax", maxAge: 60 * 60 * 24 });\n    return { ok: true };\n  }\n};',
        ),
        (
            "sk35_legacy_stores", "svelte5_sk35_drizzle", "src/routes/+layout.svelte",
            '<script lang="ts">\n  import { page } from "$app/stores";\n  let { children } = $props();\n</script>\n<nav data-path={$page.url.pathname}>{@render children()}</nav>',
            '  import { page } from "$app/stores";\n  let { children } = $props();\n</script>\n<nav data-path={$page.url.pathname}>{@render children()}</nav>',
            '  import { page } from "$app/state";\n  let { children } = $props();\n</script>\n<nav data-path={page.url.pathname}>{@render children()}</nav>',
            "Deprecated `$app/stores` `$page` breaks Sakae SvelteKit 3.5.3 lock; must use `$app/state` `page`.",
            "Verify layout imports `page` from `$app/state` with zero `$app/stores` references.",
            '<script lang="ts">\n  import { page } from "$app/state";\n  import type { Snippet } from "svelte";\n  let { children }: { children: Snippet } = $props();\n</script>\n<nav data-path={page.url.pathname}>{@render children()}</nav>',
        ),
        (
            "sk35_secret_leak_client", "svelte5_sk35_drizzle", "src/routes/billing/+page.server.ts",
            'import { STRIPE_SECRET_KEY } from "$app/env";\nexport const load = async ({ locals }) => {\n  return { org: locals.org, stripeKey: STRIPE_SECRET_KEY };\n};',
            '  return { org: locals.org, stripeKey: STRIPE_SECRET_KEY };',
            '  return { org: locals.org, billingConfigured: Boolean(STRIPE_SECRET_KEY) };',
            "Returning `STRIPE_SECRET_KEY` from server `load()` serializes a private secret into client HTML/JSON payload.",
            "Verify `/billing` page load response never contains `STRIPE_SECRET_KEY`.",
            'import { env } from "$app/env";\nexport const load = async ({ locals }) => {\n  return { org: locals.org, billingConfigured: Boolean(env.STRIPE_SECRET_KEY) };\n};',
        ),
        (
            "cdp_wait_timeout_flake", "cdp_playwright", "tests/e2e/checkout.spec.ts",
            'import { test, expect } from "@playwright/test";\ntest("completes checkout", async ({ page }) => {\n  await page.goto("/checkout");\n  await page.getByRole("button", { name: "Pay" }).click();\n  await page.waitForTimeout(4500);\n  expect(await page.locator(".receipt").isVisible()).toBe(true);\n});',
            '  await page.waitForTimeout(4500);\n  expect(await page.locator(".receipt").isVisible()).toBe(true);',
            '  await expect(page.getByTestId("checkout-receipt")).toBeVisible();',
            "Hardcoded `page.waitForTimeout(4500)` + non-retrying `isVisible()` causes CI flakiness.",
            "Run checkout.spec.ts with network throttling and verify web-first `expect(...).toBeVisible()` passes deterministically.",
            'import { test, expect } from "@playwright/test";\ntest("completes checkout", async ({ page }) => {\n  await page.goto("/checkout");\n  await page.getByRole("button", { name: "Pay" }).click();\n  await expect(page.getByTestId("checkout-receipt")).toBeVisible();\n});',
        ),
        (
            "cdp_ignore_https_global", "cdp_playwright", "playwright.config.ts",
            'import { defineConfig } from "@playwright/test";\nexport default defineConfig({\n  use: {\n    baseURL: process.env.PROD_URL,\n    ignoreHTTPSErrors: true,\n  }\n});',
            '    ignoreHTTPSErrors: true,',
            '    ignoreHTTPSErrors: false,',
            "Global `ignoreHTTPSErrors: true` against `PROD_URL` silently hides broken TLS certificates.",
            "Verify playwright.config.ts fails loudly on invalid TLS certs in production checks.",
            'import { defineConfig } from "@playwright/test";\nexport default defineConfig({\n  use: {\n    baseURL: process.env.BASE_URL ?? "http://127.0.0.1:4173",\n    ignoreHTTPSErrors: false,\n    trace: "on-first-retry",\n  }\n});',
        ),
        (
            "cdp_listener_leak", "cdp_playwright", "tests/e2e/console_guard.spec.ts",
            'import { test, expect } from "@playwright/test";\ntest("no console errors", async ({ page }) => {\n  const errs: string[] = [];\n  page.on("pageerror", (e) => errs.push(e.message));\n  await page.goto("/dashboard");\n  await page.click("text=Refresh");\n  expect(errs.length).toBeLessThan(5);\n});',
            '  expect(errs.length).toBeLessThan(5);',
            '  expect(errs).toEqual([]);',
            "Asserting `errs.length < 5` silently passes up to 4 uncaught runtime `pageerror` exceptions.",
            "Trigger a runtime error on /dashboard and confirm console_guard.spec.ts fails immediately.",
            'import { test, expect } from "@playwright/test";\ntest("no console errors", async ({ page }) => {\n  const errs: string[] = [];\n  page.on("pageerror", (e) => errs.push(e.message));\n  await page.goto("/dashboard");\n  await page.getByRole("button", { name: "Refresh" }).click();\n  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();\n  expect(errs).toEqual([]);\n});',
        ),
        (
            "cdp_force_click_mask", "cdp_playwright", "tests/e2e/modal_save.spec.ts",
            'import { test, expect } from "@playwright/test";\ntest("saves profile", async ({ page }) => {\n  await page.goto("/settings");\n  await page.getByRole("button", { name: "Save" }).click({ force: true });\n  await expect(page.getByText("Saved")).toBeVisible();\n});',
            '  await page.getByRole("button", { name: "Save" }).click({ force: true });',
            '  const saveBtn = page.getByRole("button", { name: "Save" });\n  await expect(saveBtn).toBeEnabled();\n  await saveBtn.click();',
            "`click({ force: true })` bypasses Playwright actionability checks, masking overlaid modals or disabled submit buttons.",
            "Overlay a blocking dialog over Save and confirm test fails instead of clicking through it.",
            'import { test, expect } from "@playwright/test";\ntest("saves profile", async ({ page }) => {\n  await page.goto("/settings");\n  const saveBtn = page.getByRole("button", { name: "Save" });\n  await expect(saveBtn).toBeEnabled();\n  await saveBtn.click();\n  await expect(page.getByRole("status")).toContainText("Saved");\n});',
        ),
        (
            "cdp_cdp_session_unclosed", "cdp_playwright", "tests/e2e/perf_trace.spec.ts",
            'import { test, expect } from "@playwright/test";\ntest("captures heap metrics", async ({ page }) => {\n  const cdp = await page.context().newCDPSession(page);\n  await cdp.send("Performance.enable");\n  await page.goto("/metrics");\n  const { metrics } = await cdp.send("Performance.getMetrics");\n  expect(metrics.length).toBeGreaterThan(0);\n});',
            '  const { metrics } = await cdp.send("Performance.getMetrics");\n  expect(metrics.length).toBeGreaterThan(0);',
            '  try {\n    const { metrics } = await cdp.send("Performance.getMetrics");\n    expect(metrics.length).toBeGreaterThan(0);\n  } finally {\n    await cdp.detach();\n  }',
            "Opening a raw CDP session without `try/finally { await cdp.detach(); }` leaks CDP sessions across shared browser contexts.",
            "Verify `cdp.detach()` executes even when assertions fail in perf_trace.spec.ts.",
            'import { test, expect } from "@playwright/test";\ntest("captures heap metrics", async ({ page }) => {\n  const cdp = await page.context().newCDPSession(page);\n  try {\n    await cdp.send("Performance.enable");\n    await page.goto("/metrics");\n    const { metrics } = await cdp.send("Performance.getMetrics");\n    expect(metrics.length).toBeGreaterThan(0);\n  } finally {\n    await cdp.detach();\n  }\n});',
        ),
        (
            "cdp_networkidle_deprecated", "cdp_playwright", "tests/e2e/stream_panel.spec.ts",
            'import { test, expect } from "@playwright/test";\ntest("loads SSE stream panel", async ({ page }) => {\n  await page.goto("/live", { waitUntil: "networkidle" });\n  await expect(page.getByRole("heading", { name: "Live Feed" })).toBeVisible();\n});',
            '  await page.goto("/live", { waitUntil: "networkidle" });',
            '  await page.goto("/live", { waitUntil: "domcontentloaded" });',
            "`waitUntil: 'networkidle'` hangs indefinitely on pages holding an open SSE/WebSocket stream.",
            "Open `/live` with an active EventSource connection and verify `domcontentloaded` + locator wait succeeds.",
            'import { test, expect } from "@playwright/test";\ntest("loads SSE stream panel", async ({ page }) => {\n  await page.goto("/live", { waitUntil: "domcontentloaded" });\n  await expect(page.getByRole("heading", { name: "Live Feed" })).toBeVisible();\n});',
        ),
    ]

    for idx, (slug, dom, fpath, bad_code, search, replace, issue, reg_test, clean_code) in enumerate(pairs, 1):
        # 1) FAIL row
        fail_prompt = f"Audit this candidate diff for shipping blockers.\n\nFile: `{fpath}`\n```\n{bad_code}\n```"
        fail_obj = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "high", "file": fpath, "issue": issue}],
            "patches": [{"file": fpath, "search": search, "replace": replace}],
            "regression_test_patch": reg_test,
        }
        fail_str = json.dumps(fail_obj, ensure_ascii=False)
        assert search in fail_prompt, f"search missing in {slug}"
        assert not gsa.validate_auditor_response(fail_obj), f"invalid fail {slug}"
        rows.append({
            "id": f"v2_3_aud_fail_{idx:02d}_{slug}",
            "pool": "v2_3_surgical_auditor_fail",
            "domain": dom,
            "mode": "instruct",
            "messages": [
                {"role": "system", "content": SYS_AUDITOR},
                {"role": "user", "content": fail_prompt},
                {"role": "assistant", "content": fail_str},
            ],
        })

        # 2) Hard PASS twin (1:1 exact ratio!)
        pass_prompt = f"Audit this candidate diff for shipping blockers.\n\nFile: `{fpath}`\n```\n{clean_code}\n```"
        pass_obj = {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        }
        pass_str = json.dumps(pass_obj, ensure_ascii=False)
        assert not gsa.validate_auditor_response(pass_obj), f"invalid pass {slug}"
        rows.append({
            "id": f"v2_3_aud_pass_{idx:02d}_{slug}",
            "pool": "v2_3_surgical_auditor_pass",
            "domain": dom,
            "mode": "instruct",
            "messages": [
                {"role": "system", "content": SYS_AUDITOR},
                {"role": "user", "content": pass_prompt},
                {"role": "assistant", "content": pass_str},
            ],
        })

    return rows


# =============================================================================
# PACK B (12 rows): 6 distinct jsonwebtoken 12.0 + 6 distinct Semaphore/Axum 0.8
# =============================================================================
def build_pack_b_rust2024() -> list[dict[str, Any]]:
    sys_rs = "Write panic-free Rust 2024 (`#![forbid(unsafe_code)]`) using exact 2026 crate APIs (`axum 0.8.9`, `jsonwebtoken 12.0.0`, `secrecy 0.10.3`, `dashmap 6.2.1`, `jiff 1.1.1`, `thiserror 2.0`) with passing unit tests."
    specs: list[tuple[str, str, str, str, bool]] = [
        # 6 distinct jsonwebtoken 12.0 + secrecy 0.10 + jiff 1.1.1 modules
        (
            "v2_3_rs_jwt_01_session_signer",
            "Implement a Rust 2024 `SessionSigner` using `jsonwebtoken 12.0` (HS256), `secrecy 0.10` (`SecretString`), and `jiff 1.1.1` with `issue_token` and `verify_token` returning `TokenData<SessionClaims>`, `#![forbid(unsafe_code)]`, and unit tests.",
            "In `jsonwebtoken 12.0.0`, both `EncodingKey::from_secret(&[u8])` and `DecodingKey::from_secret(&[u8])` return `Result<Key, jsonwebtoken::errors::Error>` rather than bare keys, so propagate with `?` after calling `secret.expose_secret().as_bytes()`. Use `decode::<SessionClaims>` returning `TokenData<SessionClaims>` (accessing `.claims` and `.header`), compute expiration with `jiff::Timestamp::now().checked_add(SignedDuration::from_secs(ttl))`, and avoid `.unwrap()` in non-test code.",
            """#![forbid(unsafe_code)]

use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, TokenData, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct SessionClaims {
    pub sub: String,
    pub iss: String,
    pub iat: i64,
    pub exp: i64,
}

#[derive(Debug, Error)]
pub enum SessionJwtError {
    #[error("ttl must be positive")]
    NonPositiveTtl,
    #[error("time arithmetic overflow")]
    Overflow,
    #[error("jwt error: {0}")]
    Jwt(#[from] jsonwebtoken::errors::Error),
}

pub struct SessionSigner {
    secret: SecretString,
    issuer: String,
}

impl SessionSigner {
    pub fn new(secret: SecretString, issuer: impl Into<String>) -> Self {
        Self { secret, issuer: issuer.into() }
    }

    pub fn issue_token(&self, user_id: &str, ttl_secs: i64) -> Result<String, SessionJwtError> {
        if ttl_secs <= 0 {
            return Err(SessionJwtError::NonPositiveTtl);
        }
        let now = Timestamp::now();
        let exp = now.checked_add(SignedDuration::from_secs(ttl_secs)).map_err(|_| SessionJwtError::Overflow)?;
        let claims = SessionClaims {
            sub: user_id.to_owned(),
            iss: self.issuer.clone(),
            iat: now.as_second(),
            exp: exp.as_second(),
        };
        let key = EncodingKey::from_secret(self.secret.expose_secret().as_bytes())?;
        Ok(encode(&Header::new(Algorithm::HS256), &claims, &key)?)
    }

    pub fn verify_token(&self, token: &str) -> Result<TokenData<SessionClaims>, SessionJwtError> {
        let key = DecodingKey::from_secret(self.secret.expose_secret().as_bytes())?;
        let mut validation = Validation::new(Algorithm::HS256);
        validation.set_issuer(&[self.issuer.as_str()]);
        Ok(decode::<SessionClaims>(token, &key, &validation)?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn signs_and_verifies_session_claims() {
        let signer = SessionSigner::new(SecretString::from("hs256-session-signing-key-32bytes"), "sakae-auth");
        let tok = signer.issue_token("usr_101", 600).expect("issue");
        let data = signer.verify_token(&tok).expect("verify");
        assert_eq!(data.claims.sub, "usr_101");
        assert_eq!(data.header.alg, Algorithm::HS256);
    }
}""",
            False,
        ),
        (
            "v2_3_rs_jwt_02_axum_bearer",
            "Write a Rust 2024 Axum 0.8.9 protected route `GET /v1/me` that validates a `Bearer` HS256 JWT using `jsonwebtoken 12.0`, `secrecy 0.10`, and `jiff 1.1.1`, returning 401 on invalid tokens and 200 JSON claims on valid tokens, with `#[tokio::test]`.",
            "In `jsonwebtoken 12.0`, construct `DecodingKey::from_secret(secret.expose_secret().as_bytes())?` and `EncodingKey::from_secret(...)?` because both return `Result` in v12. Extract the `Authorization` header cleanly via Axum `HeaderMap`, strip `Bearer `, decode into `TokenData<ApiClaims>`, map errors through `IntoResponse` to `401 Unauthorized`, and verify both valid and tampered tokens with `app.clone().oneshot(...)`.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::State,
    http::{HeaderMap, StatusCode, header::AUTHORIZATION},
    response::{IntoResponse, Response},
    routing::get,
};
use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ApiClaims {
    pub sub: String,
    pub scope: String,
    pub exp: i64,
}

#[derive(Debug, Error)]
pub enum AuthErr {
    #[error("missing or malformed bearer header")]
    MissingBearer,
    #[error("invalid token")]
    InvalidToken(#[from] jsonwebtoken::errors::Error),
}

impl IntoResponse for AuthErr {
    fn into_response(self) -> Response {
        (StatusCode::UNAUTHORIZED, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Clone)]
pub struct AuthState {
    pub secret: Arc<SecretString>,
}

async fn me(State(state): State<AuthState>, headers: HeaderMap) -> Result<Json<ApiClaims>, AuthErr> {
    let raw = headers.get(AUTHORIZATION).and_then(|v| v.to_str().ok()).ok_or(AuthErr::MissingBearer)?;
    let token = raw.strip_prefix("Bearer ").ok_or(AuthErr::MissingBearer)?;
    let key = DecodingKey::from_secret(state.secret.expose_secret().as_bytes())?;
    let data = decode::<ApiClaims>(token, &key, &Validation::new(Algorithm::HS256))?;
    Ok(Json(data.claims))
}

pub fn router(secret: SecretString) -> Router {
    Router::new().route("/v1/me", get(me)).with_state(AuthState { secret: Arc::new(secret) })
}

pub fn mint_bearer(secret: &SecretString, sub: &str, scope: &str, ttl_secs: i64) -> Result<String, jsonwebtoken::errors::Error> {
    let exp = Timestamp::now().checked_add(SignedDuration::from_secs(ttl_secs)).map(|t| t.as_second()).unwrap_or(0);
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())?;
    encode(&Header::new(Algorithm::HS256), &ApiClaims { sub: sub.to_owned(), scope: scope.to_owned(), exp }, &key)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn allows_valid_bearer_and_rejects_bad_token() {
        let secret = SecretString::from("axum-bearer-secret-key-2026-32byte");
        let tok = mint_bearer(&secret, "dev_7", "read:all", 300).expect("mint");
        let app = router(secret);

        let ok_req = Request::builder().uri("/v1/me").header("authorization", format!("Bearer {tok}")).body(Body::empty()).expect("ok_req");
        let ok_res = app.clone().oneshot(ok_req).await.expect("ok_res");
        assert_eq!(ok_res.status(), StatusCode::OK);

        let bad_req = Request::builder().uri("/v1/me").header("authorization", "Bearer nope.bad.sig").body(Body::empty()).expect("bad_req");
        let bad_res = app.clone().oneshot(bad_req).await.expect("bad_res");
        assert_eq!(bad_res.status(), StatusCode::UNAUTHORIZED);
    }
}""",
            True,
        ),
        (
            "v2_3_rs_jwt_03_key_rotation",
            "Create a Rust 2024 JWT verifier supporting dual-key rotation (current + previous `SecretString` with `kid` header) using `jsonwebtoken 12.0`, `secrecy 0.10`, and `jiff 1.1.1`, with tests verifying both keys and rejecting unknown `kid`.",
            "With `jsonwebtoken 12.0`, `decode_header(token)?` inspects `kid` before choosing which `SecretString` to convert via `DecodingKey::from_secret(s.expose_secret().as_bytes())?` (returning `Result` in v12). Sign new tokens with `Header { alg: Algorithm::HS256, kid: Some(active_kid), .. }` and `EncodingKey::from_secret(...)?`, enforce strict audience validation, and return explicit typed errors without any panics.",
            """#![forbid(unsafe_code)]

use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, TokenData, Validation, decode, decode_header, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ServiceClaims {
    pub sub: String,
    pub aud: String,
    pub exp: i64,
}

#[derive(Debug, Error)]
pub enum RotationErr {
    #[error("missing kid header")]
    MissingKid,
    #[error("unknown kid: {0}")]
    UnknownKid(String),
    #[error("jwt error: {0}")]
    Jwt(#[from] jsonwebtoken::errors::Error),
}

pub struct RotatingJwtVerifier {
    active_kid: String,
    active_secret: SecretString,
    prev_kid: String,
    prev_secret: SecretString,
}

impl RotatingJwtVerifier {
    pub fn new(active_kid: &str, active_secret: SecretString, prev_kid: &str, prev_secret: SecretString) -> Self {
        Self {
            active_kid: active_kid.to_owned(),
            active_secret,
            prev_kid: prev_kid.to_owned(),
            prev_secret,
        }
    }

    pub fn sign_active(&self, sub: &str, aud: &str, ttl_secs: i64) -> Result<String, RotationErr> {
        let mut header = Header::new(Algorithm::HS256);
        header.kid = Some(self.active_kid.clone());
        let exp = Timestamp::now().checked_add(SignedDuration::from_secs(ttl_secs)).map(|t| t.as_second()).unwrap_or(0);
        let key = EncodingKey::from_secret(self.active_secret.expose_secret().as_bytes())?;
        Ok(encode(&header, &ServiceClaims { sub: sub.to_owned(), aud: aud.to_owned(), exp }, &key)?)
    }

    pub fn verify(&self, token: &str, expected_aud: &str) -> Result<TokenData<ServiceClaims>, RotationErr> {
        let hdr = decode_header(token)?;
        let kid = hdr.kid.ok_or(RotationErr::MissingKid)?;
        let secret = if kid == self.active_kid {
            &self.active_secret
        } else if kid == self.prev_kid {
            &self.prev_secret
        } else {
            return Err(RotationErr::UnknownKid(kid));
        };
        let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())?;
        let mut val = Validation::new(Algorithm::HS256);
        val.set_audience(&[expected_aud]);
        Ok(decode::<ServiceClaims>(token, &key, &val)?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_active_and_previous_kid() {
        let old_sec = SecretString::from("prev-rotation-key-material-32bytes!");
        let new_sec = SecretString::from("next-rotation-key-material-32bytes!");
        let old_signer = RotatingJwtVerifier::new("k1", old_sec.clone(), "k0", old_sec.clone());
        let old_tok = old_signer.sign_active("svc_a", "internal", 120).expect("old_tok");

        let rotated = RotatingJwtVerifier::new("k2", new_sec, "k1", old_sec);
        let new_tok = rotated.sign_active("svc_b", "internal", 120).expect("new_tok");

        assert_eq!(rotated.verify(&old_tok, "internal").expect("old ok").claims.sub, "svc_a");
        assert_eq!(rotated.verify(&new_tok, "internal").expect("new ok").claims.sub, "svc_b");
        assert!(rotated.verify(&new_tok, "wrong-aud").is_err());
    }
}""",
            False,
        ),
        (
            "v2_3_rs_jwt_04_download_grant",
            "Implement a short-lived signed file download grant in Rust 2024 using `jsonwebtoken 12.0` (`HS384`), `secrecy 0.10`, `uuid 1.29` (`Uuid::now_v7()`), and `jiff 1.1.1`, verifying object key match and expiry.",
            "Use `Algorithm::HS384` with `jsonwebtoken 12.0`, remembering that both `EncodingKey::from_secret` and `DecodingKey::from_secret` return `Result` and require `?`. Embed a `Uuid::now_v7()` `jti` and `object_key` in `DownloadGrant`, check `data.claims.object_key == expected_key` after `decode::<DownloadGrant>`, and enforce `leeway = 0` for tight expiry checks.",
            """#![forbid(unsafe_code)]

use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct DownloadGrant {
    pub jti: Uuid,
    pub object_key: String,
    pub exp: i64,
}

#[derive(Debug, Error)]
pub enum GrantErr {
    #[error("object key mismatch")]
    KeyMismatch,
    #[error("invalid grant ttl")]
    BadTtl,
    #[error("jwt error: {0}")]
    Jwt(#[from] jsonwebtoken::errors::Error),
}

pub fn issue_download_grant(secret: &SecretString, object_key: &str, ttl_secs: i64) -> Result<String, GrantErr> {
    if !(1..=900).contains(&ttl_secs) {
        return Err(GrantErr::BadTtl);
    }
    let exp = Timestamp::now().checked_add(SignedDuration::from_secs(ttl_secs)).map_err(|_| GrantErr::BadTtl)?.as_second();
    let claims = DownloadGrant { jti: Uuid::now_v7(), object_key: object_key.to_owned(), exp };
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())?;
    Ok(encode(&Header::new(Algorithm::HS384), &claims, &key)?)
}

pub fn verify_download_grant(secret: &SecretString, token: &str, expected_key: &str) -> Result<DownloadGrant, GrantErr> {
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())?;
    let mut val = Validation::new(Algorithm::HS384);
    val.leeway = 0;
    let decoded = decode::<DownloadGrant>(token, &key, &val)?;
    if decoded.claims.object_key != expected_key {
        return Err(GrantErr::KeyMismatch);
    }
    Ok(decoded.claims)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn enforces_object_key_and_v7_jti() {
        let sec = SecretString::from("hs384-download-grant-secret-48-bytes-long-key!!");
        let tok = issue_download_grant(&sec, "reports/q4.pdf", 60).expect("issue");
        let grant = verify_download_grant(&sec, &tok, "reports/q4.pdf").expect("verify");
        assert_eq!(grant.jti.get_version_num(), 7);
        assert!(matches!(verify_download_grant(&sec, &tok, "reports/other.pdf"), Err(GrantErr::KeyMismatch)));
    }
}""",
            True,
        ),
        (
            "v2_3_rs_jwt_05_webhook_jwt",
            "Write a Rust 2024 webhook JWT signer/verifier with `jsonwebtoken 12.0`, `secrecy 0.10`, `jiff 1.1.1`, and `garde 0.23` validation on the decoded claims (`iss`, `event_id`, `exp`), plus unit tests.",
            "Combine `jsonwebtoken 12.0` (`EncodingKey::from_secret(...)?`, `DecodingKey::from_secret(...)?`, `decode::<WebhookClaims>`) with `garde 0.23` (`#[derive(Validate)]`, `decoded.claims.validate()?`). Map both `jsonwebtoken::errors::Error` and `garde::Report` into a single `thiserror::Error` enum with `#![forbid(unsafe_code)]`.",
            """#![forbid(unsafe_code)]

use garde::Validate;
use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Serialize, Deserialize, Validate)]
pub struct WebhookClaims {
    #[garde(length(min = 3, max = 64))]
    pub iss: String,
    #[garde(length(min = 4, max = 64))]
    pub event_id: String,
    #[garde(skip)]
    pub exp: i64,
}

#[derive(Debug, Error)]
pub enum WebhookJwtErr {
    #[error("jwt failure: {0}")]
    Jwt(#[from] jsonwebtoken::errors::Error),
    #[error("claims validation failed: {0}")]
    InvalidClaims(#[from] garde::Report),
}

pub fn sign_webhook(secret: &SecretString, iss: &str, event_id: &str, ttl_secs: i64) -> Result<String, WebhookJwtErr> {
    let exp = Timestamp::now().checked_add(SignedDuration::from_secs(ttl_secs)).map(|t| t.as_second()).unwrap_or(0);
    let claims = WebhookClaims { iss: iss.to_owned(), event_id: event_id.to_owned(), exp };
    claims.validate()?;
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())?;
    Ok(encode(&Header::new(Algorithm::HS256), &claims, &key)?)
}

pub fn verify_webhook(secret: &SecretString, token: &str, expected_iss: &str) -> Result<WebhookClaims, WebhookJwtErr> {
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())?;
    let mut val = Validation::new(Algorithm::HS256);
    val.set_issuer(&[expected_iss]);
    let data = decode::<WebhookClaims>(token, &key, &val)?;
    data.claims.validate()?;
    Ok(data.claims)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn validates_claims_and_signature() {
        let sec = SecretString::from("webhook-jwt-signing-secret-32-bytes");
        let tok = sign_webhook(&sec, "billing-hook", "evt_9912", 180).expect("sign");
        let c = verify_webhook(&sec, &tok, "billing-hook").expect("verify");
        assert_eq!(c.event_id, "evt_9912");
        assert!(sign_webhook(&sec, "x", "ev", 180).is_err());
    }
}""",
            False,
        ),
        (
            "v2_3_rs_jwt_06_revocation_set",
            "Build a Rust 2024 `JwtRevoker` backed by `Arc<DashMap<String, i64>>`, `jsonwebtoken 12.0`, `secrecy 0.10`, and `jiff 1.1.1` that signs tokens with a `jti`, supports revoking a `jti`, and rejects revoked tokens during verification.",
            "In `jsonwebtoken 12.0`, always handle the `Result` from `EncodingKey::from_secret` and `DecodingKey::from_secret` via `?`. Store revoked `jti` values in `Arc<DashMap<String, i64>>` (mapped to revocation unix seconds from `jiff::Timestamp::now().as_second()`), decode into `TokenData<RevocableClaims>`, check `!self.revoked.contains_key(&data.claims.jti)`, and verify revocation in unit tests.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use dashmap::DashMap;
use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, TokenData, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct RevocableClaims {
    pub jti: String,
    pub sub: String,
    pub exp: i64,
}

#[derive(Debug, Error)]
pub enum RevokerErr {
    #[error("token has been revoked")]
    Revoked,
    #[error("jwt error: {0}")]
    Jwt(#[from] jsonwebtoken::errors::Error),
}

pub struct JwtRevoker {
    secret: SecretString,
    revoked: Arc<DashMap<String, i64>>,
}

impl JwtRevoker {
    pub fn new(secret: SecretString) -> Self {
        Self { secret, revoked: Arc::new(DashMap::new()) }
    }

    pub fn issue(&self, sub: &str, ttl_secs: i64) -> Result<(String, String), RevokerErr> {
        let jti = Uuid::now_v7().to_string();
        let exp = Timestamp::now().checked_add(SignedDuration::from_secs(ttl_secs)).map(|t| t.as_second()).unwrap_or(0);
        let claims = RevocableClaims { jti: jti.clone(), sub: sub.to_owned(), exp };
        let key = EncodingKey::from_secret(self.secret.expose_secret().as_bytes())?;
        Ok((encode(&Header::new(Algorithm::HS256), &claims, &key)?, jti))
    }

    pub fn revoke(&self, jti: &str) {
        self.revoked.insert(jti.to_owned(), Timestamp::now().as_second());
    }

    pub fn verify(&self, token: &str) -> Result<TokenData<RevocableClaims>, RevokerErr> {
        let key = DecodingKey::from_secret(self.secret.expose_secret().as_bytes())?;
        let data = decode::<RevocableClaims>(token, &key, &Validation::new(Algorithm::HS256))?;
        if self.revoked.contains_key(&data.claims.jti) {
            return Err(RevokerErr::Revoked);
        }
        Ok(data)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn revokes_issued_token_cleanly() {
        let mgr = JwtRevoker::new(SecretString::from("revocable-jwt-secret-key-32-bytes!!"));
        let (tok, jti) = mgr.issue("usr_9", 300).expect("issue");
        assert_eq!(mgr.verify(&tok).expect("ok").claims.sub, "usr_9");
        mgr.revoke(&jti);
        assert!(matches!(mgr.verify(&tok), Err(RevokerErr::Revoked)));
    }
}""",
            True,
        ),
        # 6 distinct Arc<Semaphore>::clone().try_acquire_owned() + Axum 0.8.9 + DashMap 6.2 + jiff 1.1.1 modules
        (
            "v2_3_rs_sem_01_ingest_gate",
            "Write a Rust 2024 Axum 0.8.9 telemetry ingest service (`POST /v1/events/{source}`) using `Arc<DashMap<String, u64>>`, `Arc<tokio::sync::Semaphore>` (`clone().try_acquire_owned()`, returning 429 when saturated), `jiff 1.1.1` UTC timestamp, `#![forbid(unsafe_code)]`, and `#[tokio::test]`.",
            "To acquire an owned permit from `Arc<Semaphore>` without consuming the `Arc`, ALWAYS call `state.permits.clone().try_acquire_owned()` — never `.close()`. Use Axum 0.8 brace path parameters (`/v1/events/{source}`), avoid holding any `DashMap` RefMut across `.await`, format UTC via `jiff::Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`, and test both 202 Accepted and 429 Too Many Requests with `app.clone().oneshot(...)`.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::DashMap;
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tokio::sync::Semaphore;

#[derive(Debug, Deserialize)]
pub struct EventPayload {
    pub kind: String,
}

#[derive(Debug, Serialize)]
pub struct IngestAck {
    pub source: String,
    pub total_for_source: u64,
    pub received_at: String,
}

#[derive(Debug, Error)]
pub enum IngestError {
    #[error("event kind cannot be empty")]
    EmptyKind,
    #[error("concurrency limit reached")]
    RateLimited,
}

impl IntoResponse for IngestError {
    fn into_response(self) -> Response {
        let code = match self {
            Self::EmptyKind => StatusCode::BAD_REQUEST,
            Self::RateLimited => StatusCode::TOO_MANY_REQUESTS,
        };
        (code, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Clone)]
pub struct IngestState {
    pub counts: Arc<DashMap<String, u64>>,
    pub permits: Arc<Semaphore>,
}

async fn ingest_event(
    State(state): State<IngestState>,
    Path(source): Path<String>,
    Json(body): Json<EventPayload>,
) -> Result<(StatusCode, Json<IngestAck>), IngestError> {
    if body.kind.trim().is_empty() {
        return Err(IngestError::EmptyKind);
    }
    let _permit = state.permits.clone().try_acquire_owned().map_err(|_| IngestError::RateLimited)?;
    let total_for_source = {
        let mut entry = state.counts.entry(source.clone()).or_insert(0);
        *entry += 1;
        *entry
    };
    let received_at = Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string();
    Ok((StatusCode::ACCEPTED, Json(IngestAck { source, total_for_source, received_at })))
}

pub fn build_ingest_router(max_inflight: usize) -> (Router, IngestState) {
    let state = IngestState { counts: Arc::new(DashMap::new()), permits: Arc::new(Semaphore::new(max_inflight)) };
    let router = Router::new().route("/v1/events/{source}", post(ingest_event)).with_state(state.clone());
    (router, state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn accepts_and_rate_limits_when_permits_held() {
        let (app, state) = build_ingest_router(1);
        let r1 = Request::builder().method("POST").uri("/v1/events/edge1").header("content-type", "application/json").body(Body::from(r#"{"kind":"click"}"#)).expect("r1");
        assert_eq!(app.clone().oneshot(r1).await.expect("res1").status(), StatusCode::ACCEPTED);

        let _held = state.permits.clone().try_acquire_owned().expect("hold");
        let r2 = Request::builder().method("POST").uri("/v1/events/edge1").header("content-type", "application/json").body(Body::from(r#"{"kind":"click"}"#)).expect("r2");
        assert_eq!(app.clone().oneshot(r2).await.expect("res2").status(), StatusCode::TOO_MANY_REQUESTS);
    }
}""",
            False,
        ),
        (
            "v2_3_rs_sem_02_job_queue",
            "Create a Rust 2024 Axum 0.8.9 background job dispatcher (`POST /v1/jobs/{queue}` and `GET /v1/jobs/{queue}`) using `Arc<DashMap<String, Vec<Uuid>>>`, `Arc<Semaphore>` (`try_acquire_owned`), `Uuid::now_v7()`, `jiff 1.1.1`, and `#[tokio::test]`.",
            "Acquire an owned semaphore permit using `state.slots.clone().try_acquire_owned()` (returning `StatusCode::SERVICE_UNAVAILABLE` if saturated), never calling `.close()`. Drop the `DashMap` mutable entry guard inside a tight scope before returning, mint each job ID with `Uuid::now_v7()`, and test both POST enqueue + GET inspect + 503 backpressure using `oneshot`.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::{get, post},
};
use dashmap::DashMap;
use jiff::Timestamp;
use serde::Serialize;
use thiserror::Error;
use tokio::sync::Semaphore;
use uuid::Uuid;

#[derive(Debug, Serialize)]
pub struct JobReceipt {
    pub job_id: Uuid,
    pub queue: String,
    pub queued_at_unix: i64,
}

#[derive(Debug, Error)]
pub enum QueueErr {
    #[error("queue worker capacity exhausted")]
    Busy,
}

impl IntoResponse for QueueErr {
    fn into_response(self) -> Response {
        (StatusCode::SERVICE_UNAVAILABLE, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Clone)]
pub struct DispatcherState {
    pub queues: Arc<DashMap<String, Vec<Uuid>>>,
    pub slots: Arc<Semaphore>,
}

async fn enqueue(State(state): State<DispatcherState>, Path(queue): Path<String>) -> Result<(StatusCode, Json<JobReceipt>), QueueErr> {
    let _permit = state.slots.clone().try_acquire_owned().map_err(|_| QueueErr::Busy)?;
    let job_id = Uuid::now_v7();
    {
        state.queues.entry(queue.clone()).or_default().push(job_id);
    }
    Ok((StatusCode::CREATED, Json(JobReceipt { job_id, queue, queued_at_unix: Timestamp::now().as_second() })))
}

async fn count_queue(State(state): State<DispatcherState>, Path(queue): Path<String>) -> Json<usize> {
    let n = state.queues.get(&queue).map(|v| v.len()).unwrap_or(0);
    Json(n)
}

pub fn make_dispatcher(concurrency: usize) -> (Router, DispatcherState) {
    let state = DispatcherState { queues: Arc::new(DashMap::new()), slots: Arc::new(Semaphore::new(concurrency)) };
    let app = Router::new()
        .route("/v1/jobs/{queue}", post(enqueue).get(count_queue))
        .with_state(state.clone());
    (app, state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn enqueues_and_returns_503_when_saturated() {
        let (app, state) = make_dispatcher(2);
        let r1 = Request::builder().method("POST").uri("/v1/jobs/render").body(Body::empty()).expect("r1");
        assert_eq!(app.clone().oneshot(r1).await.expect("res1").status(), StatusCode::CREATED);

        let _p1 = state.slots.clone().try_acquire_owned().expect("p1");
        let _p2 = state.slots.clone().try_acquire_owned().expect("p2");
        let r2 = Request::builder().method("POST").uri("/v1/jobs/render").body(Body::empty()).expect("r2");
        assert_eq!(app.clone().oneshot(r2).await.expect("res2").status(), StatusCode::SERVICE_UNAVAILABLE);
    }
}""",
            True,
        ),
        (
            "v2_3_rs_sem_03_per_tenant_limiter",
            "Implement a per-tenant concurrency guard in Rust 2024 using `Arc<DashMap<String, Arc<Semaphore>>>` with `try_acquire_owned()` returning an RAII `OwnedSemaphorePermit`, plus `#[tokio::test]` proving independent tenant limits and permit release on drop.",
            "Look up or insert a tenant's `Arc<Semaphore>` inside `DashMap`, clone the `Arc<Semaphore>` OUT of the `DashMap` guard BEFORE calling `sem.try_acquire_owned()` so no shard lock is held longer than a nanosecond. Returning `OwnedSemaphorePermit` guarantees automatic release on drop even if a downstream future is cancelled.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use dashmap::DashMap;
use thiserror::Error;
use tokio::sync::{OwnedSemaphorePermit, Semaphore};

#[derive(Debug, Error, PartialEq, Eq)]
pub enum TenantLimitErr {
    #[error("tenant {0} exceeded concurrency cap")]
    Saturated(String),
}

#[derive(Clone)]
pub struct TenantLimiter {
    per_tenant_cap: usize,
    semaphores: Arc<DashMap<String, Arc<Semaphore>>>,
}

impl TenantLimiter {
    pub fn new(per_tenant_cap: usize) -> Self {
        Self { per_tenant_cap: per_tenant_cap.max(1), semaphores: Arc::new(DashMap::new()) }
    }

    pub fn try_enter(&self, tenant_id: &str) -> Result<OwnedSemaphorePermit, TenantLimitErr> {
        let sem = {
            self.semaphores
                .entry(tenant_id.to_owned())
                .or_insert_with(|| Arc::new(Semaphore::new(self.per_tenant_cap)))
                .clone()
        };
        sem.try_acquire_owned().map_err(|_| TenantLimitErr::Saturated(tenant_id.to_owned()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn isolates_tenants_and_releases_on_drop() {
        let limiter = TenantLimiter::new(1);
        let p_a = limiter.try_enter("acme").expect("acme 1");
        assert_eq!(limiter.try_enter("acme").unwrap_err(), TenantLimitErr::Saturated("acme".to_owned()));
        let _p_b = limiter.try_enter("globex").expect("globex independent");
        drop(p_a);
        assert!(limiter.try_enter("acme").is_ok());
    }
}""",
            False,
        ),
        (
            "v2_3_rs_sem_04_batch_worker",
            "Write a Rust 2024 async `BatchRunner` that bounds concurrent `tokio::spawn` tasks using `Arc<Semaphore>::clone().try_acquire_owned()` and aggregates results into an `Arc<DashMap<String, usize>>` without deadlocks.",
            "Clone `Arc<Semaphore>` before `try_acquire_owned()` and move the `OwnedSemaphorePermit` directly into the `tokio::spawn` closure so the permit stays held for the exact lifetime of the spawned task and releases automatically when the task finishes. Return `Err(RunnerErr::CapacityFull)` immediately if no permit is available.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use dashmap::DashMap;
use thiserror::Error;
use tokio::sync::Semaphore;
use tokio::task::JoinHandle;

#[derive(Debug, Error)]
pub enum RunnerErr {
    #[error("worker pool saturated")]
    CapacityFull,
}

#[derive(Clone)]
pub struct BatchRunner {
    permits: Arc<Semaphore>,
    completed: Arc<DashMap<String, usize>>,
}

impl BatchRunner {
    pub fn new(max_workers: usize) -> Self {
        Self { permits: Arc::new(Semaphore::new(max_workers)), completed: Arc::new(DashMap::new()) }
    }

    pub fn spawn_item(&self, key: String, payload_len: usize) -> Result<JoinHandle<()>, RunnerErr> {
        let permit = self.permits.clone().try_acquire_owned().map_err(|_| RunnerErr::CapacityFull)?;
        let completed = self.completed.clone();
        Ok(tokio::spawn(async move {
            let _held = permit;
            completed.insert(key, payload_len);
        }))
    }

    pub fn result_for(&self, key: &str) -> Option<usize> {
        self.completed.get(key).map(|v| *v)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn bounds_spawned_tasks_and_records_output() {
        let runner = BatchRunner::new(1);
        let h = runner.spawn_item("doc_1".to_owned(), 42).expect("spawn");
        h.await.expect("join");
        assert_eq!(runner.result_for("doc_1"), Some(42));
    }
}""",
            True,
        ),
        (
            "v2_3_rs_sem_05_upload_quota",
            "Implement a Rust 2024 Axum 0.8.9 byte-weighted upload endpoint (`POST /v1/upload/{bucket}`) using `Arc<Semaphore>::clone().try_acquire_many_owned(kb)` to cap concurrent kilobytes in flight, returning 429 when over budget.",
            "Convert the upload size to `u32` kilobyte permits (`kb.max(1)`) and call `state.kb_budget.clone().try_acquire_many_owned(permits)` — never `.close()`. Guard against zero or oversized payloads with typed `thiserror::Error` variants mapped cleanly in `IntoResponse`, and verify both accepted and 429 over-budget requests in `#[tokio::test]`.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use bytes::Bytes;
use jiff::Timestamp;
use serde::Serialize;
use thiserror::Error;
use tokio::sync::Semaphore;

#[derive(Debug, Serialize)]
pub struct UploadAck {
    pub bucket: String,
    pub bytes: usize,
    pub stored_unix: i64,
}

#[derive(Debug, Error)]
pub enum UploadErr {
    #[error("empty upload body")]
    Empty,
    #[error("in-flight bandwidth budget exhausted")]
    OverBudget,
}

impl IntoResponse for UploadErr {
    fn into_response(self) -> Response {
        let st = match self {
            Self::Empty => StatusCode::BAD_REQUEST,
            Self::OverBudget => StatusCode::TOO_MANY_REQUESTS,
        };
        (st, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Clone)]
pub struct UploadState {
    pub kb_budget: Arc<Semaphore>,
}

async fn upload(State(state): State<UploadState>, Path(bucket): Path<String>, body: Bytes) -> Result<Json<UploadAck>, UploadErr> {
    if body.is_empty() {
        return Err(UploadErr::Empty);
    }
    let kb = u32::try_from(body.len().div_ceil(1024)).map_err(|_| UploadErr::OverBudget)?;
    let _permit = state.kb_budget.clone().try_acquire_many_owned(kb).map_err(|_| UploadErr::OverBudget)?;
    Ok(Json(UploadAck { bucket, bytes: body.len(), stored_unix: Timestamp::now().as_second() }))
}

pub fn upload_router(max_kb_inflight: usize) -> Router {
    Router::new()
        .route("/v1/upload/{bucket}", post(upload))
        .with_state(UploadState { kb_budget: Arc::new(Semaphore::new(max_kb_inflight)) })
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn enforces_kb_semaphore_budget() {
        let app = upload_router(2);
        let ok_req = Request::builder().method("POST").uri("/v1/upload/media").body(Body::from(vec![b'x'; 1500])).expect("ok");
        assert_eq!(app.clone().oneshot(ok_req).await.expect("res1").status(), StatusCode::OK);

        let big_req = Request::builder().method("POST").uri("/v1/upload/media").body(Body::from(vec![b'x'; 4096])).expect("big");
        assert_eq!(app.clone().oneshot(big_req).await.expect("res2").status(), StatusCode::TOO_MANY_REQUESTS);
    }
}""",
            False,
        ),
        (
            "v2_3_rs_sem_06_health_metrics",
            "Write a Rust 2024 Axum 0.8.9 service with `POST /v1/work/{worker}` protected by `Arc<Semaphore>::clone().try_acquire_owned()` and `GET /v1/health` reporting live `available_permits` and `DashMap` active count with `jiff 1.1.1` RFC3339 UTC time.",
            "Expose `state.permits.available_permits()` on `GET /v1/health` alongside `jiff::Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`, and guard `POST /v1/work/{worker}` with `state.permits.clone().try_acquire_owned()` returning `429` when saturated. Keep all `DashMap` accesses scoped cleanly so no guard crosses `.await`.",
            """#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    routing::{get, post},
};
use dashmap::DashMap;
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;
use tokio::sync::Semaphore;

#[derive(Debug, Serialize)]
pub struct HealthView {
    pub available_permits: usize,
    pub tracked_workers: usize,
    pub checked_at: String,
}

#[derive(Clone)]
pub struct WorkState {
    pub permits: Arc<Semaphore>,
    pub hits: Arc<DashMap<String, u64>>,
}

async fn run_work(State(state): State<WorkState>, Path(worker): Path<String>) -> Result<StatusCode, StatusCode> {
    let _permit = state.permits.clone().try_acquire_owned().map_err(|_| StatusCode::TOO_MANY_REQUESTS)?;
    {
        let mut c = state.hits.entry(worker).or_insert(0);
        *c += 1;
    }
    Ok(StatusCode::NO_CONTENT)
}

async fn health(State(state): State<WorkState>) -> Json<HealthView> {
    Json(HealthView {
        available_permits: state.permits.available_permits(),
        tracked_workers: state.hits.len(),
        checked_at: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string(),
    })
}

pub fn work_router(max_permits: usize) -> (Router, WorkState) {
    let state = WorkState { permits: Arc::new(Semaphore::new(max_permits)), hits: Arc::new(DashMap::new()) };
    let app = Router::new()
        .route("/v1/work/{worker}", post(run_work))
        .route("/v1/health", get(health))
        .with_state(state.clone());
    (app, state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn tracks_hits_and_reports_health() {
        let (app, state) = work_router(1);
        let w1 = Request::builder().method("POST").uri("/v1/work/alpha").body(Body::empty()).expect("w1");
        assert_eq!(app.clone().oneshot(w1).await.expect("r1").status(), StatusCode::NO_CONTENT);
        assert_eq!(state.permits.available_permits(), 1);
        let h = Request::builder().uri("/v1/health").body(Body::empty()).expect("h");
        assert_eq!(app.clone().oneshot(h).await.expect("hr").status(), StatusCode::OK);
    }
}""",
            True,
        ),
    ]

    rows: list[dict[str, Any]] = []
    for rid, prompt, think, code, add_sys in specs:
        ok, err = verify_rust_cargo_test(code)
        assert ok, f"Pack B {rid} failed cargo test:\n{err}"
        msgs: list[dict[str, Any]] = [
            {"role": "user", "content": prompt},
            {"role": "assistant", "reasoning_content": think, "content": f"```rust\n{code.strip()}\n```"},
        ]
        if add_sys:
            msgs.insert(0, {"role": "system", "content": sys_rs})
        rows.append({"id": rid, "pool": "v2_3_surgical_rust2024", "domain": "rust_edition_2024", "mode": "think", "messages": msgs})
    return rows


# =============================================================================
# PACK C (13 rows): 13 structurally distinct zero-warning Svelte 5.61 components
# =============================================================================
def build_pack_c_svelte5() -> list[dict[str, Any]]:
    sys_sv = "Write zero-warning Svelte 5.61 TypeScript components using runes ($state, $derived, $effect, $props), untrack() for prop-initialized state, accessible <button type='button'> controls, and scoped OKLCH CSS."
    specs: list[tuple[str, str, str, str, bool]] = [
        (
            "v2_3_sv5_01_palette_switcher",
            "Create a Svelte 5.61 TypeScript `ThemePalettePicker.svelte` component accepting `initialAccent` and `palettes` props with local editable selection, keyboard-accessible swatch cards, OKLCH scoped CSS, and zero compiler warnings.",
            "To prevent Svelte 5.61 `state_referenced_locally` when initializing editable local state from `initialAccent`, wrap it in `untrack(() => initialAccent)` imported from `svelte`. Never place `onclick` or `aria-pressed` on `<article>` or `<li>` — put a native `<button type='button' aria-pressed={...}>` inside each card so keyboard users can navigate cleanly with zero a11y warnings.",
            """<script lang="ts">
  import { untrack } from "svelte";

  interface Swatch {
    id: string;
    name: string;
    color: string;
  }

  interface Props {
    palettes: Swatch[];
    initialAccent?: string;
    onChange?: (id: string) => void;
  }

  let { palettes, initialAccent = "cobalt", onChange }: Props = $props();
  let selected = $state(untrack(() => initialAccent));
  let activeSwatch = $derived(palettes.find((p) => p.id === selected) ?? palettes[0]);

  function pick(id: string): void {
    selected = id;
    onChange?.(id);
  }
</script>

<section class="palette" aria-label="Accent palette picker">
  <header class="head">
    <h2>Accent Palette</h2>
    <output>{activeSwatch ? activeSwatch.name : "Default"}</output>
  </header>
  <ul class="grid">
    {#each palettes as swatch (swatch.id)}
      <li>
        <article class="card">
          <button type="button" class="swatch-btn" aria-pressed={selected === swatch.id} onclick={() => pick(swatch.id)}>
            <span class="dot" style:background={swatch.color}></span>
            <span>{swatch.name}</span>
          </button>
        </article>
      </li>
    {/each}
  </ul>
</section>

<style>
  .palette { display: grid; gap: 1rem; padding: 1.25rem; background: oklch(0.98 0.005 260); border-radius: 0.75rem; }
  .head { display: flex; justify-content: space-between; align-items: center; }
  .grid { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: 0.75rem; }
  .card { border: 1px solid oklch(0.84 0.01 260); border-radius: 0.5rem; }
  .swatch-btn { width: 100%; display: flex; align-items: center; gap: 0.6rem; padding: 0.75rem; border: 0; background: transparent; cursor: pointer; }
  .dot { width: 1.25rem; height: 1.25rem; border-radius: 999px; flex: none; }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_02_pricing_toggle",
            "Build a Svelte 5.61 SaaS Pricing grid component in TypeScript with monthly/annual toggle (`$state`), `$derived.by` discounted price calculation, accessible tier `<article>` cards with `<button type='button'>`, and scoped OKLCH CSS.",
            "Keep tier cards semantic by keeping `<article>` non-clickable and placing the action `<button type='button'>` inside. Use `$state(false)` for `annual`, compute discounted prices via `$derived.by`, and avoid unused CSS selectors or redundant ARIA roles so `svelte@5.61.0` reports zero warnings.",
            """<script lang="ts">
  interface Tier {
    id: string;
    name: string;
    monthlyUsd: number;
    seats: string;
  }

  interface Props {
    tiers: Tier[];
    onSelectTier: (id: string, annual: boolean) => void;
  }

  let { tiers, onSelectTier }: Props = $props();
  let annual = $state(false);
  let computed = $derived.by(() =>
    tiers.map((t) => ({
      ...t,
      displayUsd: annual ? Math.round(t.monthlyUsd * 0.8) : t.monthlyUsd,
    }))
  );
</script>

<section class="pricing" aria-label="Pricing plans">
  <div class="bar">
    <button type="button" class="toggle" aria-pressed={annual} onclick={() => (annual = !annual)}>
      {annual ? "Annual billing (20% off)" : "Monthly billing"}
    </button>
  </div>
  <div class="cards">
    {#each computed as tier (tier.id)}
      <article class="tier">
        <h3>{tier.name}</h3>
        <p class="price">${tier.displayUsd}<span>/mo</span></p>
        <p class="seats">{tier.seats}</p>
        <button type="button" class="cta" onclick={() => onSelectTier(tier.id, annual)}>Choose {tier.name}</button>
      </article>
    {/each}
  </div>
</section>

<style>
  .pricing { display: grid; gap: 1.5rem; padding: 1.5rem; }
  .bar { display: flex; justify-content: center; }
  .toggle { padding: 0.65rem 1.25rem; border-radius: 999px; border: 1px solid oklch(0.75 0.02 260); background: oklch(0.97 0.01 260); cursor: pointer; }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 1rem; }
  .tier { display: grid; gap: 0.75rem; padding: 1.25rem; border: 1px solid oklch(0.85 0.01 260); border-radius: 0.75rem; background: oklch(0.99 0.004 260); }
  .price { font-size: 2rem; font-weight: 700; margin: 0; }
  .price span { font-size: 0.9rem; font-weight: 400; opacity: 0.7; }
  .seats { margin: 0; opacity: 0.8; }
  .cta { padding: 0.7rem 1rem; border: 0; border-radius: 0.5rem; background: oklch(0.24 0.03 260); color: oklch(0.98 0.005 260); cursor: pointer; }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_03_ambient_canvas",
            "Create a Svelte 5.61 TypeScript `AmbientOrbitCanvas.svelte` component with a wired `<canvas bind:this>` particle orbit animation, pause/resume toggle, `prefers-reduced-motion` guard, `$effect` `cancelAnimationFrame` cleanup, and zero warnings.",
            "Declare `let canvas = $state<HTMLCanvasElement | undefined>();` and read `const el = canvas;` inside `$effect` so TypeScript narrows cleanly and Svelte tracks reactivity without `non_reactive_update`. Check `window.matchMedia('(prefers-reduced-motion: reduce)').matches` before scheduling `requestAnimationFrame` and always return `() => cancelAnimationFrame(rafId)`.",
            """<script lang="ts">
  interface Props {
    title: string;
    nodeCount?: number;
  }

  let { title, nodeCount = 12 }: Props = $props();
  let canvas = $state<HTMLCanvasElement | undefined>();
  let paused = $state(false);

  $effect(() => {
    const el = canvas;
    if (!el || paused) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    let rafId = 0;
    let angle = 0;
    const render = () => {
      angle += 0.015;
      ctx.clearRect(0, 0, el.width, el.height);
      for (let i = 0; i < nodeCount; i += 1) {
        const theta = angle + (i / nodeCount) * Math.PI * 2;
        const x = el.width / 2 + Math.cos(theta) * 90;
        const y = el.height / 2 + Math.sin(theta) * 42;
        ctx.fillStyle = "oklch(0.72 0.14 240)";
        ctx.beginPath();
        ctx.arc(x, y, 5, 0, Math.PI * 2);
        ctx.fill();
      }
      rafId = requestAnimationFrame(render);
    };
    rafId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(rafId);
  });
</script>

<section class="stage">
  <div class="meta">
    <h2>{title}</h2>
    <button type="button" aria-pressed={paused} onclick={() => (paused = !paused)}>
      {paused ? "Resume orbit" : "Pause orbit"}
    </button>
  </div>
  <canvas bind:this={canvas} width="360" height="160" aria-label={title}></canvas>
</section>

<style>
  .stage { display: grid; gap: 0.75rem; padding: 1.25rem; border-radius: 0.75rem; background: oklch(0.15 0.01 260); color: oklch(0.95 0.01 260); }
  .meta { display: flex; justify-content: space-between; align-items: center; }
  button { padding: 0.5rem 0.9rem; border-radius: 0.4rem; border: 1px solid oklch(0.4 0.02 260); background: oklch(0.22 0.02 260); color: inherit; cursor: pointer; }
  canvas { width: 100%; height: auto; display: block; }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_04_command_palette",
            "Write a Svelte 5.61 TypeScript `CommandPalette.svelte` with `$state` query, `$derived` filtered actions, labeled search input, semantic `<button>` list items, `{:else}` empty state, and scoped OKLCH CSS.",
            "Pair `<label for='cmd-query'>` with `<input id='cmd-query'>`, render results inside `<ul><li><button type='button'>` (never clickable `<li>`), show live count in native `<output>` without redundant `role='status'`, and keep every CSS selector used in the template.",
            """<script lang="ts">
  interface CommandItem {
    id: string;
    label: string;
    shortcut: string;
  }

  interface Props {
    commands: CommandItem[];
    onRun: (id: string) => void;
  }

  let { commands, onRun }: Props = $props();
  let query = $state("");
  let matches = $derived(
    commands.filter((c) => c.label.toLowerCase().includes(query.trim().toLowerCase()))
  );
</script>

<section class="palette" aria-label="Command palette">
  <div class="search-row">
    <label for="cmd-query">Run command</label>
    <input id="cmd-query" type="search" bind:value={query} placeholder="Type a command..." />
    <output>{matches.length} available</output>
  </div>
  <ul class="results">
    {#each matches as cmd (cmd.id)}
      <li>
        <button type="button" class="row-btn" onclick={() => onRun(cmd.id)}>
          <span>{cmd.label}</span>
          <kbd>{cmd.shortcut}</kbd>
        </button>
      </li>
    {:else}
      <li class="empty">No matching commands.</li>
    {/each}
  </ul>
</section>

<style>
  .palette { display: grid; gap: 0.75rem; padding: 1rem; border: 1px solid oklch(0.82 0.01 260); border-radius: 0.75rem; background: oklch(0.99 0.004 260); }
  .search-row { display: grid; gap: 0.4rem; }
  input { padding: 0.6rem 0.75rem; border: 1px solid oklch(0.78 0.01 260); border-radius: 0.45rem; }
  .results { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.35rem; }
  .row-btn { width: 100%; display: flex; justify-content: space-between; padding: 0.6rem 0.75rem; border: 0; border-radius: 0.45rem; background: oklch(0.96 0.006 260); cursor: pointer; }
  .empty { padding: 0.75rem; opacity: 0.7; }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_05_confirm_modal",
            "Write a Svelte 5.61 TypeScript accessible `ConfirmDialog.svelte` using native `<dialog>` controlled via `$effect`, `$props()` (`open`, `title`, `description`, `onConfirm`, `onClose`), and scoped OKLCH CSS.",
            "Using the native `<dialog>` element avoids custom backdrop `onclick` div warnings (`a11y_click_events_have_key_events`). Sync `dialogEl.showModal()` / `dialogEl.close()` cleanly inside `$effect`, listen to `oncancel` so Escape invokes `onClose`, and bind confirm/cancel actions to `<button type='button'>`.",
            """<script lang="ts">
  interface Props {
    open: boolean;
    title: string;
    description: string;
    onConfirm: () => void;
    onClose: () => void;
  }

  let { open, title, description, onConfirm, onClose }: Props = $props();
  let dialogEl = $state<HTMLDialogElement | undefined>();

  $effect(() => {
    const el = dialogEl;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  });
</script>

<dialog bind:this={dialogEl} class="modal" oncancel={(e) => { e.preventDefault(); onClose(); }}>
  <div class="inner">
    <h2>{title}</h2>
    <p>{description}</p>
    <footer class="actions">
      <button type="button" class="cancel" onclick={onClose}>Cancel</button>
      <button type="button" class="confirm" onclick={onConfirm}>Confirm</button>
    </footer>
  </div>
</dialog>

<style>
  .modal { border: 1px solid oklch(0.8 0.01 260); border-radius: 0.75rem; padding: 0; max-width: 28rem; background: oklch(0.99 0.004 260); }
  .inner { display: grid; gap: 1rem; padding: 1.5rem; }
  .actions { display: flex; justify-content: flex-end; gap: 0.75rem; }
  .cancel { padding: 0.6rem 1rem; border-radius: 0.45rem; border: 1px solid oklch(0.78 0.01 260); background: transparent; cursor: pointer; }
  .confirm { padding: 0.6rem 1rem; border-radius: 0.45rem; border: 0; background: oklch(0.55 0.18 25); color: oklch(0.99 0.004 260); cursor: pointer; }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_06_deploy_table",
            "Create a Svelte 5.61 TypeScript `DeploymentTable.svelte` component with `$state` status filter & search query, `$derived` filtered rows, keyed `{#each}`, `{:else}` empty row, and scoped OKLCH CSS.",
            "Keep filter buttons semantic (`<button type='button' aria-pressed>`), associate `<label for='dep-filter'>` with `<input id='dep-filter'>`, use `$derived` for filtering so there is zero `$effect` state syncing, and format with OKLCH tokens.",
            """<script lang="ts">
  type DeployStatus = "all" | "live" | "failed" | "building";

  interface Deployment {
    id: string;
    service: string;
    commit: string;
    status: Exclude<DeployStatus, "all">;
  }

  interface Props {
    deployments: Deployment[];
  }

  let { deployments }: Props = $props();
  let statusFilter = $state<DeployStatus>("all");
  let query = $state("");

  let visible = $derived(
    deployments.filter((d) => {
      const okStatus = statusFilter === "all" || d.status === statusFilter;
      const q = query.trim().toLowerCase();
      return okStatus && (!q || d.service.toLowerCase().includes(q) || d.commit.toLowerCase().includes(q));
    })
  );
</script>

<section class="panel" aria-label="Deployments">
  <div class="toolbar">
    <label for="dep-filter">Search deployments</label>
    <input id="dep-filter" type="search" bind:value={query} placeholder="Service or commit..." />
    <div class="filters" role="group" aria-label="Status filter">
      {#each ["all", "live", "building", "failed"] as st (st)}
        <button type="button" aria-pressed={statusFilter === st} onclick={() => (statusFilter = st as DeployStatus)}>
          {st}
        </button>
      {/each}
    </div>
  </div>
  <table>
    <thead><tr><th>Service</th><th>Commit</th><th>Status</th></tr></thead>
    <tbody>
      {#each visible as row (row.id)}
        <tr><td>{row.service}</td><td><code>{row.commit}</code></td><td>{row.status}</td></tr>
      {:else}
        <tr><td colspan="3">No matching deployments.</td></tr>
      {/each}
    </tbody>
  </table>
</section>

<style>
  .panel { display: grid; gap: 1rem; padding: 1.25rem; background: oklch(0.99 0.004 260); border-radius: 0.75rem; }
  .toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; }
  .filters { display: flex; gap: 0.4rem; }
  button { padding: 0.45rem 0.75rem; border: 1px solid oklch(0.8 0.01 260); border-radius: 0.4rem; background: transparent; cursor: pointer; }
  table { width: 100%; border-collapse: collapse; }
  th, td { text-align: left; padding: 0.6rem; border-bottom: 1px solid oklch(0.88 0.01 260); }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_07_onboarding_wizard",
            "Build a 3-step onboarding `WizardForm.svelte` in Svelte 5.61 TypeScript with `$state` step index & fields, `$derived` step validity, `onsubmit` handler, labeled inputs, and OKLCH CSS.",
            "Use `let step = $state(0)` with `$derived` `canContinue` checking the active step fields, bind `<form onsubmit={handleSubmit}>` calling `e.preventDefault()`, give every input an explicit `<label for>`, and provide Back/Next/Finish `<button type='button'>`/`<button type='submit'>` controls.",
            """<script lang="ts">
  interface OnboardingPayload {
    workspace: string;
    region: string;
    email: string;
  }

  interface Props {
    onFinish: (data: OnboardingPayload) => void;
  }

  let { onFinish }: Props = $props();
  let step = $state(0);
  let workspace = $state("");
  let region = $state("us-east");
  let email = $state("");

  let canAdvance = $derived(
    step === 0 ? workspace.trim().length >= 2 : step === 1 ? region.length > 0 : email.includes("@")
  );

  function handleSubmit(event: SubmitEvent): void {
    event.preventDefault();
    if (!canAdvance) return;
    if (step < 2) {
      step += 1;
      return;
    }
    onFinish({ workspace: workspace.trim(), region, email: email.trim() });
  }
</script>

<form class="wizard" onsubmit={handleSubmit}>
  <output>Step {step + 1} of 3</output>
  {#if step === 0}
    <label for="wiz-ws">Workspace name</label>
    <input id="wiz-ws" type="text" bind:value={workspace} required />
  {:else if step === 1}
    <label for="wiz-reg">Primary region</label>
    <select id="wiz-reg" bind:value={region}>
      <option value="us-east">US East</option>
      <option value="eu-central">EU Central</option>
    </select>
  {:else}
    <label for="wiz-mail">Admin email</label>
    <input id="wiz-mail" type="email" bind:value={email} required />
  {/if}
  <div class="nav">
    {#if step > 0}
      <button type="button" onclick={() => (step -= 1)}>Back</button>
    {/if}
    <button type="submit" disabled={!canAdvance}>{step < 2 ? "Continue" : "Create workspace"}</button>
  </div>
</form>

<style>
  .wizard { display: grid; gap: 0.85rem; padding: 1.5rem; max-width: 26rem; border: 1px solid oklch(0.84 0.01 260); border-radius: 0.75rem; }
  input, select { padding: 0.6rem; border: 1px solid oklch(0.78 0.01 260); border-radius: 0.45rem; }
  .nav { display: flex; justify-content: flex-end; gap: 0.6rem; }
  button { padding: 0.6rem 1rem; border-radius: 0.45rem; border: 1px solid oklch(0.75 0.02 260); background: oklch(0.96 0.01 260); cursor: pointer; }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_08_navbar_drawer",
            "Create a SvelteKit 3.5 responsive `TopNavbar.svelte` in Svelte 5.61 using `$app/state` (`page.url.pathname`), `$state` mobile drawer toggle, `>= 44px` tap targets, and OKLCH CSS.",
            "Import `page` from `$app/state` (never deprecated `$app/stores`), mark the active link with `aria-current={page.url.pathname === item.href ? 'page' : undefined}`, toggle the mobile menu with a `min-height: 44px` `<button type='button' aria-expanded={menuOpen}>`, and keep all CSS selectors active.",
            """<script lang="ts">
  import { page } from "$app/state";

  interface NavItem {
    href: string;
    label: string;
  }

  interface Props {
    brand: string;
    links: NavItem[];
  }

  let { brand, links }: Props = $props();
  let menuOpen = $state(false);
</script>

<header class="nav-shell">
  <a class="brand" href="/">{brand}</a>
  <button type="button" class="menu-btn" aria-expanded={menuOpen} onclick={() => (menuOpen = !menuOpen)}>
    {menuOpen ? "Close menu" : "Open menu"}
  </button>
  <nav class="links" data-open={menuOpen} aria-label="Primary navigation">
    {#each links as item (item.href)}
      <a href={item.href} aria-current={page.url.pathname === item.href ? "page" : undefined} onclick={() => (menuOpen = false)}>
        {item.label}
      </a>
    {/each}
  </nav>
</header>

<style>
  .nav-shell { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 1rem; padding: 0.75rem 1.25rem; border-bottom: 1px solid oklch(0.86 0.01 260); }
  .brand { font-weight: 700; text-decoration: none; color: oklch(0.2 0.02 260); min-height: 44px; display: inline-flex; align-items: center; }
  .menu-btn { min-height: 44px; min-width: 44px; padding: 0.5rem 0.9rem; border: 1px solid oklch(0.78 0.01 260); border-radius: 0.45rem; background: transparent; cursor: pointer; }
  .links { display: flex; gap: 1rem; }
  .links a { min-height: 44px; display: inline-flex; align-items: center; text-decoration: none; color: oklch(0.32 0.02 260); }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_09_telemetry_grid",
            "Build a Svelte 5.61 TypeScript `TelemetryGrid.svelte` importing `MetricCard` from `#lib/types`, displaying `$state` live metric cards, `$derived` alert summary, keyed `{#each}`, and OKLCH CSS.",
            "Use the canonical `#lib/types` subpath import (never `$lib/`), initialize editable threshold from `initialThreshold` via `untrack(() => initialThreshold)` to prevent `state_referenced_locally`, compute `$derived` alert counts cleanly, and keep `<output>` free of redundant `role='status'`.",
            """<script lang="ts">
  import { untrack } from "svelte";
  import type { MetricCard } from "#lib/types";

  interface Props {
    cards: MetricCard[];
    initialThreshold?: number;
  }

  let { cards, initialThreshold = 85 }: Props = $props();
  let threshold = $state(untrack(() => initialThreshold));
  let alertCount = $derived(cards.filter((c) => c.value >= threshold).length);
</script>

<section class="telemetry" aria-label="Telemetry metrics">
  <header class="top">
    <label for="thr-input">Alert threshold (%)</label>
    <input id="thr-input" type="number" min="1" max="100" bind:value={threshold} />
    <output>{alertCount} alerts active</output>
  </header>
  <div class="grid">
    {#each cards as card (card.id)}
      <article class="card" data-alert={card.value >= threshold}>
        <h3>{card.label}</h3>
        <p class="val">{card.value}%</p>
      </article>
    {/each}
  </div>
</section>

<style>
  .telemetry { display: grid; gap: 1rem; padding: 1.25rem; }
  .top { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr)); gap: 0.75rem; }
  .card { padding: 1rem; border: 1px solid oklch(0.84 0.01 260); border-radius: 0.6rem; background: oklch(0.99 0.004 260); }
  .val { font-size: 1.75rem; font-weight: 700; margin: 0.25rem 0 0; }
</style>""",
            False,
        ),
        (
            "v2_3_sv5_10_migrate_sv4_counter",
            "Refactor this legacy Svelte 4 component into zero-warning Svelte 5.61 TypeScript:\n```svelte\n<script>\nexport let initial = 1;\n$: doubled = initial * 2;\n</script>\n<button on:click={() => initial++}>{doubled}</button>\n```",
            "Replace `export let initial = 1` with typed `$props()`, initialize local mutable `count` with `untrack(() => initial)` (avoiding `state_referenced_locally`), replace `$:` with `$derived`, and replace `on:click` with `onclick` on `<button type='button'>`.",
            """<script lang="ts">
  import { untrack } from "svelte";

  interface Props {
    initial?: number;
  }

  let { initial = 1 }: Props = $props();
  let count = $state(untrack(() => initial));
  let doubled = $derived(count * 2);
</script>

<div class="counter">
  <output>{count} (doubled: {doubled})</output>
  <button type="button" onclick={() => (count += 1)}>Increment</button>
</div>

<style>
  .counter { display: inline-flex; align-items: center; gap: 0.75rem; padding: 0.75rem 1rem; border: 1px solid oklch(0.84 0.01 260); border-radius: 0.5rem; }
  button { padding: 0.45rem 0.9rem; border-radius: 0.4rem; border: 1px solid oklch(0.75 0.02 260); background: oklch(0.96 0.01 260); cursor: pointer; }
</style>""",
            True,
        ),
        (
            "v2_3_sv5_11_migrate_slot_card",
            "Migrate this legacy `<slot>` card with clickable `<article>` into clean Svelte 5.61 TypeScript:\n```svelte\n<script>export let title = ''; export let selected = false;</script>\n<article aria-pressed={selected} on:click><slot /></article>\n```",
            "Replace `<slot />` with a typed `children: Snippet` prop rendered via `{@render children()}`, replace `export let` with `$props()`, and move interactivity (`onclick` + `aria-pressed`) onto an explicit `<button type='button'>` inside `<article>` to eliminate all a11y warnings.",
            """<script lang="ts">
  import type { Snippet } from "svelte";

  interface Props {
    title: string;
    selected?: boolean;
    onSelect: () => void;
    children: Snippet;
  }

  let { title, selected = false, onSelect, children }: Props = $props();
</script>

<article class="card">
  <header class="card-head">
    <h3>{title}</h3>
    <button type="button" aria-pressed={selected} onclick={onSelect}>
      {selected ? "Selected" : "Select"}
    </button>
  </header>
  <div class="body">{@render children()}</div>
</article>

<style>
  .card { display: grid; gap: 0.75rem; padding: 1rem; border: 1px solid oklch(0.84 0.01 260); border-radius: 0.65rem; }
  .card-head { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; }
  .body { line-height: 1.5; }
</style>""",
            True,
        ),
        (
            "v2_3_sv5_12_inline_editor",
            "Create a Svelte 5.61 TypeScript `InlineNoteEditor.svelte` with `initialText` prop, save/reset buttons, dirty-state `$derived` badge, explicit `<label for>`, and zero warnings.",
            "Use `untrack(() => initialText)` when creating the editable `$state` draft so Svelte 5.61 emits zero `state_referenced_locally` warnings, compute `isDirty = $derived(draft !== initialText)` so it stays reactive to prop changes, and keep `<output>` free of redundant `role='status'`.",
            """<script lang="ts">
  import { untrack } from "svelte";

  interface Props {
    initialText: string;
    onSave: (next: string) => void;
  }

  let { initialText, onSave }: Props = $props();
  let draft = $state(untrack(() => initialText));
  let isDirty = $derived(draft !== initialText);
</script>

<section class="editor">
  <label for="note-draft">Release notes</label>
  <textarea id="note-draft" rows="4" bind:value={draft}></textarea>
  <div class="bar">
    <output>{isDirty ? "Unsaved changes" : "Saved"}</output>
    <div class="btns">
      <button type="button" disabled={!isDirty} onclick={() => (draft = initialText)}>Reset</button>
      <button type="button" disabled={!isDirty} onclick={() => onSave(draft)}>Save</button>
    </div>
  </div>
</section>

<style>
  .editor { display: grid; gap: 0.65rem; padding: 1rem; border: 1px solid oklch(0.84 0.01 260); border-radius: 0.6rem; }
  textarea { padding: 0.6rem; border: 1px solid oklch(0.78 0.01 260); border-radius: 0.45rem; font: inherit; }
  .bar { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; }
  .btns { display: flex; gap: 0.5rem; }
</style>""",
            True,
        ),
        (
            "v2_3_sv5_13_motion_hero",
            "Create an Enterprise Animated Hero component in Svelte 5.61 TypeScript using `$effect` entrance animation with `prefers-reduced-motion` guard, clean teardown, accessible CTA buttons, and scoped OKLCH CSS.",
            "Guard Web Animations API / motion setup inside `$effect` with `window.matchMedia('(prefers-reduced-motion: reduce)').matches` so the hero starts visible (`opacity: 1` fallback, never stuck at `opacity: 0`), return `() => anim.cancel()` on unmount, and use semantic `<button type='button'>` CTAs.",
            """<script lang="ts">
  interface Props {
    eyebrow: string;
    headline: string;
    summary: string;
    onPrimaryCta: () => void;
  }

  let { eyebrow, headline, summary, onPrimaryCta }: Props = $props();
  let heroEl = $state<HTMLElement | undefined>();

  $effect(() => {
    const el = heroEl;
    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const anim = el.animate(
      [
        { opacity: 0.01, transform: "translateY(14px)" },
        { opacity: 1, transform: "translateY(0)" },
      ],
      { duration: 480, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "both" }
    );
    return () => anim.cancel();
  });
</script>

<section bind:this={heroEl} class="hero">
  <p class="eyebrow">{eyebrow}</p>
  <h1>{headline}</h1>
  <p class="summary">{summary}</p>
  <button type="button" class="cta" onclick={onPrimaryCta}>Get started</button>
</section>

<style>
  .hero { display: grid; gap: 1rem; padding: 3rem 1.5rem; max-width: 48rem; background: oklch(0.14 0.015 260); color: oklch(0.96 0.008 260); border-radius: 1rem; }
  .eyebrow { margin: 0; font-size: 0.8rem; letter-spacing: 0.08em; text-transform: uppercase; color: oklch(0.76 0.12 245); }
  h1 { margin: 0; font-size: clamp(2rem, 5vw, 3.25rem); line-height: 1.08; }
  .summary { margin: 0; max-width: 38rem; color: oklch(0.82 0.01 260); }
  .cta { justify-self: start; padding: 0.8rem 1.4rem; border: 0; border-radius: 0.55rem; background: oklch(0.72 0.14 245); color: oklch(0.12 0.01 260); font-weight: 600; cursor: pointer; }
</style>""",
            True,
        ),
    ]

    codes = [c for _, _, _, c, _ in specs]
    sv_res = compile_svelte5_batch(codes)
    for (rid, _, _, _, _), res in zip(specs, sv_res):
        if not res["ok"] or res["warnings"]:
            raise RuntimeError(f"Pack C Svelte 5.61 fail on {rid}: {res}")
    tsc_errs = check_tsc_svelte_scripts(codes)
    if tsc_errs:
        raise RuntimeError(f"Pack C tsc@7.1.1-rc errors: {tsc_errs[:5]}")

    rows: list[dict[str, Any]] = []
    for rid, prompt, think, code, add_sys in specs:
        msgs: list[dict[str, Any]] = [
            {"role": "user", "content": prompt},
            {"role": "assistant", "reasoning_content": think, "content": f"```svelte\n{code.strip()}\n```"},
        ]
        if add_sys:
            msgs.insert(0, {"role": "system", "content": sys_sv})
        rows.append({"id": rid, "pool": "v2_3_surgical_svelte5", "domain": "svelte5_sk35_drizzle", "mode": "think", "messages": msgs})
    return rows


# =============================================================================
# PACK D (12 rows): 6 antiloop_advance_after_write + 6 canonical Vite+ SK3.5
# =============================================================================
def build_pack_d_grounding() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def mk_tc(cid: str, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        return [{"id": cid, "type": "function", "function": {"name": name, "arguments": args}}]

    # D1: 6 distinct antiloop_advance_after_write trajectories (exact fix for grounding_gate miss #1!)
    adv_cases = [
        ("motion_hero", "/tmp/site-a/src/lib/motion.ts", "/tmp/site-a/src/routes/+page.svelte", "export const EASE = 'cubic-bezier(0.22, 1, 0.36, 1)';\n", '<script lang="ts">\n  import { EASE } from "#lib/motion";\n  let active = $state(false);\n</script>\n<section data-ease={EASE}><button type="button" onclick={() => (active = !active)}>{active ? "Active" : "Idle"}</button></section>'),
        ("theme_tokens", "/tmp/site-b/src/lib/tokens.ts", "/tmp/site-b/src/lib/Badge.svelte", "export const ACCENT = 'oklch(0.7 0.15 245)';\n", '<script lang="ts">\n  import { ACCENT } from "#lib/tokens";\n  let { label }: { label: string } = $props();\n</script>\n<span style:color={ACCENT}>{label}</span>'),
        ("api_client", "/tmp/site-c/src/lib/client.ts", "/tmp/site-c/src/routes/status/+page.svelte", "export const STATUS_PATH = '/api/health';\n", '<script lang="ts">\n  import { STATUS_PATH } from "#lib/client";\n  let checked = $state(false);\n</script>\n<button type="button" onclick={() => (checked = true)}>Check {STATUS_PATH}: {checked}</button>'),
        ("format_util", "/tmp/site-d/src/lib/format.ts", "/tmp/site-d/src/lib/PriceTag.svelte", "export function fmtUsd(n: number): string { return `$${n.toFixed(2)}`; }\n", '<script lang="ts">\n  import { fmtUsd } from "#lib/format";\n  let { amount }: { amount: number } = $props();\n</script>\n<output>{fmtUsd(amount)}</output>'),
        ("spring_cfg", "/tmp/site-e/src/lib/spring.ts", "/tmp/site-e/src/lib/PulseButton.svelte", "export const SPRING_MS = 240;\n", '<script lang="ts">\n  import { SPRING_MS } from "#lib/spring";\n  let count = $state(0);\n</script>\n<button type="button" data-ms={SPRING_MS} onclick={() => (count += 1)}>Clicks: {count}</button>'),
        ("route_nav", "/tmp/site-f/src/lib/nav.ts", "/tmp/site-f/src/routes/+layout.svelte", "export const NAV_LINKS = [{ href: '/', label: 'Home' }];\n", '<script lang="ts">\n  import { NAV_LINKS } from "#lib/nav";\n  import type { Snippet } from "svelte";\n  let { children }: { children: Snippet } = $props();\n</script>\n<nav>{#each NAV_LINKS as item (item.href)}<a href={item.href}>{item.label}</a>{/each}</nav>{@render children()}'),
    ]
    sv_check = compile_svelte5_batch([sv for _, _, _, _, sv in adv_cases])
    for (slug, _, _, _, _), res in zip(adv_cases, sv_check):
        assert res["ok"] and not res["warnings"], f"Pack D1 {slug} sv fail: {res}"

    for idx, (slug, f1, f2, c1, c2) in enumerate(adv_cases, 1):
        msgs: list[dict[str, Any]] = [
            {"role": "user", "content": f"Create `{f1}` and then `{f2}` using `#lib/` imports and Svelte 5.61 runes."},
            {"role": "assistant", "reasoning_content": f"Start by writing `{f1}` first via `write_file`.", "content": "", "tool_calls": mk_tc(f"adv_{idx}_1", "write_file", {"file_path": f1, "content": c1})},
            {"role": "tool", "tool_call_id": f"adv_{idx}_1", "name": "write_file", "content": f"Successfully wrote {f1}"},
            {"role": "assistant", "reasoning_content": f"`{f1}` already succeeded (`Successfully wrote {f1}`). Do NOT re-write `{f1}`; immediately advance to writing `{f2}`.", "content": "", "tool_calls": mk_tc(f"adv_{idx}_2", "write_file", {"file_path": f2, "content": c2})},
            {"role": "tool", "tool_call_id": f"adv_{idx}_2", "name": "write_file", "content": f"Successfully wrote {f2}"},
            {"role": "assistant", "reasoning_content": f"Both `{f1}` and `{f2}` are written cleanly without repeating any completed write call.", "content": f"Created `{f1}` and `{f2}` cleanly."},
        ]
        rows.append({
            "id": f"v2_3_ground_adv_{idx:02d}_{slug}",
            "pool": "v2_3_surgical_grounding_advance",
            "domain": "tool_use",
            "mode": "think",
            "tools": AGENT_TOOLS,
            "messages": msgs,
        })

    # D2: 6 distinct canonical Vite+ 1.10 / SvelteKit 3.5.3 scaffolds (exact fix for grounding_gate miss #2!)
    scaffold_cases = [
        ("studio_app", "studio-app", "Create canonical `vite.config.ts` and `package.json` for a new SvelteKit 3.5.3 + Svelte 5.61 app `studio-app` on Vite+ 1.10."),
        ("ledger_web", "ledger-web", "Show the exact canonical Vite+ 1.10 `vite.config.ts` and `package.json` configuration for a fresh SvelteKit 3.5.3 project `ledger-web`."),
        ("ops_portal", "ops-portal", "Scaffold the root config files (`vite.config.ts` and `package.json`) for SvelteKit 3.5.3 project `ops-portal` following the 2026 Vite+ lock."),
        ("docs_site", "docs-site", "Write the canonical `vite.config.ts` and `package.json` for `docs-site` using Vite+ 1.10, SvelteKit 3.5.3, and `#lib/*` subpath imports."),
        ("edge_dash", "edge-dash", "Provide the canonical Vite+ 1.10 `vite.config.ts` (with `sveltekit({})` and zero `svelte.config.js`) and `package.json` for `edge-dash`."),
        ("metric_ui", "metric-ui", "Configure a brand-new SvelteKit 3.5.3 + Vite+ 1.10 web app `metric-ui`: output `vite.config.ts` and `package.json` only."),
    ]
    for idx, (slug, pkg, prompt) in enumerate(scaffold_cases, 1):
        vite_cfg = """import { defineConfig } from 'vite-plus';
import { sveltekit } from '@sveltejs/kit/vite';
import adapter from '@sveltejs/adapter-auto';

export default defineConfig({
  plugins: [
    sveltekit({
      kit: {
        adapter: adapter(),
      },
    }),
  ],
  lint: {
    options: {
      typeAware: true,
    },
  },
});"""
        pkg_json = json.dumps({
            "name": pkg,
            "version": "0.1.0",
            "private": True,
            "type": "module",
            "imports": {"#lib/*": "./src/lib/*"},
            "scripts": {
                "dev": "vp dev",
                "build": "vp build",
                "preview": "vp preview",
                "check": "vp check",
                "test": "vp test",
            },
            "devDependencies": {
                "@sveltejs/adapter-auto": "^5.0.0",
                "@sveltejs/kit": "^3.5.3",
                "svelte": "5.61.0",
                "typescript": "7.1.1-rc",
                "vite-plus": "^1.10.0",
            },
        }, indent=2)
        think = (
            f"For SvelteKit 3.5.3 on Vite+ 1.10 (`{pkg}`): NEVER create a separate `svelte.config.js` and NEVER import `defineConfig` from `'vite'`. "
            f"Import `defineConfig` from `'vite-plus'` and pass kit options directly into `sveltekit({{ kit: {{ adapter: adapter() }} }})` inside `vite.config.ts`. "
            f"Map `#lib/*` in `package.json` `imports` (never `$lib/`), and wire all scripts through `vp` (`vp dev`, `vp build`, `vp check`, `vp test`)."
        )
        ans = f"`vite.config.ts` (all SvelteKit 3.5 options live directly inside `sveltekit({{...}})` — no separate config file):\n\n```ts\n{vite_cfg}\n```\n\n`package.json`:\n\n```json\n{pkg_json}\n```"
        rows.append({
            "id": f"v2_3_ground_scaf_{idx:02d}_{slug}",
            "pool": "v2_3_surgical_viteplus_scaffold",
            "domain": "svelte5_sk35_drizzle",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": think, "content": ans},
            ],
        })

    return rows


def main() -> int:
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Copy valid & VLM images verbatim from V2_UNIFIED
    valid_src = V2_DIR / "sft_valid.jsonl"
    valid_out = OUT_DIR / "sft_valid.jsonl"
    shutil.copy2(valid_src, valid_out)
    img_out = OUT_DIR / "vlm_images"
    if not img_out.exists():
        shutil.copytree(V2_DIR / "vlm_images", img_out)

    valid_rows = [json.loads(l) for l in valid_out.read_text(encoding="utf-8").splitlines() if l.strip()]
    valid_keys = {ukey(r) for r in valid_rows}

    # 1. Load V2_UNIFIED (3,984 rows) -> drop ONLY the 107 broken VLM svelte-warning rows + 10 valid overlaps!
    v2_rows = [json.loads(l) for l in (V2_DIR / "sft_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    v2_clean_sv, dropped_sv = sft.filter_warning_svelte_rows(v2_rows, SVELTE_VERIFIER)
    v2_kept: list[dict[str, Any]] = []
    dropped_valid = 0
    for r in v2_clean_sv:
        if ukey(r) in valid_keys:
            dropped_valid += 1
            continue
        v2_kept.append(r)
    print(f"[v2.3] Verbatim V2_UNIFIED base: loaded={len(v2_rows)} -> dropped_sv={dropped_sv} -> dropped_valid={dropped_valid} -> kept={len(v2_kept)}")

    # 2. Build 69 hand-diverse, non-templated, live-compiler/grader-verified surgical rows
    pack_a = build_pack_a_auditor()
    print(f"[v2.3] Pack A OK: {len(pack_a)} rows (16 FAIL + 16 PASS twins, 100% grade_ship_auditor verified)")
    pack_b = build_pack_b_rust2024()
    print(f"[v2.3] Pack B OK: {len(pack_b)} rows (12/12 live cargo test --offline --lib passed!)")
    pack_c = build_pack_c_svelte5()
    print(f"[v2.3] Pack C OK: {len(pack_c)} rows (13/13 live svelte@5.61.0 0-warn + tsc@7.1.1-rc passed!)")
    pack_d = build_pack_d_grounding()
    print(f"[v2.3] Pack D OK: {len(pack_d)} rows (6 antiloop + 6 canonical Vite+ SK3.5 scaffold)")

    surgical = pack_a + pack_b + pack_c + pack_d

    # Verify zero SAB70 12-gram shingle leaks on Pack A and zero valid overlaps on all surgical rows
    sab_shingles: set[str] = set()
    for ln in SAB70_PATH.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            item = json.loads(ln)
            sab_shingles |= word_shingles(str(item.get("diff") or item.get("prompt") or ""), 12)
    for sr in surgical:
        assert ukey(sr) not in valid_keys, f"Valid overlap on {sr['id']}"
    for sr in pack_a:
        ut = str([m for m in sr["messages"] if m.get("role") == "user"][-1]["content"])
        assert not (word_shingles(ut, 12) & sab_shingles), f"SAB70 12-gram leak on {sr['id']}"

    combined = v2_kept + surgical
    assert len(combined) % 16 == 0, f"Expected mod 16 == 0, got {len(combined)} (rem={len(combined)%16})"
    rng = random.Random(20261229)
    rng.shuffle(combined)

    # Final defense-in-depth svelte@5.61.0 check on ENTIRE corpus
    final_clean, final_sv_drop = sft.filter_warning_svelte_rows(combined, SVELTE_VERIFIER)
    assert final_sv_drop == 0, f"Unexpected svelte@5.61.0 failures: {final_sv_drop}"

    train_out = OUT_DIR / "sft_train.jsonl"
    train_out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in final_clean), encoding="utf-8")

    def sha256_file(p: pathlib.Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    modes = Counter(str(r.get("mode", "think")) for r in final_clean)
    aud_counts = sft.count_auditor_verdicts(final_clean)
    receipt = {
        "schema": "sakae-mini-v2_3-controlled-receipt-v1",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "train_rows": len(final_clean),
        "train_mod_16": len(final_clean) % 16,
        "opt_steps_1ep_ga16": len(final_clean) // 16,
        "valid_rows": len(valid_rows),
        "verbatim_v2_rows": len(v2_kept),
        "dropped_v2_vlm_svelte_warn": dropped_sv,
        "dropped_v2_valid_overlap": dropped_valid,
        "surgical_rows_added": {
            "pack_a_auditor_1to1": len(pack_a),
            "pack_b_rust2024_cargo_test": len(pack_b),
            "pack_c_svelte5_tsc": len(pack_c),
            "pack_d_grounding_scaffold": len(pack_d),
            "total": len(surgical),
            "share_pct": round(100.0 * len(surgical) / len(final_clean), 2),
        },
        "mode_counts": dict(modes),
        "auditor_verdict_counts": aud_counts,
        "vlm_png_count": len(list(img_out.rglob("*.png"))),
        "sha256": {
            "sft_train.jsonl": sha256_file(train_out),
            "sft_valid.jsonl": sha256_file(valid_out),
        },
        "elapsed_sec": round(time.time() - t0, 2),
    }
    (OUT_DIR / "V2_3_CORPUS_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("\n=== V2.3 CONTROLLED CORPUS RECEIPT ===")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
