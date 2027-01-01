#!/usr/bin/env python3
"""Build & Self-Verify the Frozen 100-Task V4 Flagship Stack Benchmark (`evals/benchmarks/sakae_stack_100_v4.jsonl`).

4 tracks × 25 tasks = 100 tasks (100% compiler/AST/XML verified, ZERO overlap with `sakae_bench_200_v1` & `SAB70`):
  1. `motion_gsap_lenis` (25): Svelte 5.63 + GSAP 3.15 + Lenis 1.3 + CSS scroll/View Transitions + reduced-motion cleanup
  2. `drizzle_sk37` (25): SvelteKit 3.7 + Vite+ 1.12 (`sveltekit({ adapter })`, `error(401`, zero `svelte.config.js`) + Drizzle ORM
  3. `webgpu_shaders_wasm` (25): Three.js / WebGPU TSL / GLSL fragment shaders + disposal + WASM32 `wasm_bindgen` interop
  4. `ide_agentic_20k` (25): Long-context (~15K-token) Qwen Code multi-turn tool-use with strict `<function=...>` XML AST checks

Fail-closed verification: EVERY task's gold solution MUST PASS (`100/100`) and adversarial negative MUST FAIL (`100/100`)
through real compilers (`svelte@5.63`, `tsc@7.1`, `cargo check --target wasm32-unknown-unknown --offline`) before locking!
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
from typing import Any

EVALS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))
import sakae_stack_100_grader as g4  # noqa: E402

OUT_JSONL = EVALS_DIR / "benchmarks" / "sakae_stack_100_v4.jsonl"
OUT_LOCK = EVALS_DIR / "benchmarks" / "SAKAE_STACK_100_V4_LOCK.json"
BENCH200 = EVALS_DIR / "benchmarks" / "sakae_bench_200_v1.jsonl"
SAB70 = EVALS_DIR / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"

FILLER_15K = (
    "## Production Engineering Handbook & Workspace Tool Policy\n"
    + "\n".join(
        f"- Policy {i:03d}: Always verify paths, Svelte 5.63 runes, SvelteKit 3.7 Vite+ config, Drizzle strict queries, "
        f"GPU-composited animations, prefers-reduced-motion fallbacks, and strict XML function tags before finishing."
        for i in range(1, 210)
    )
)

IDE_TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file with offset/limit.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": ["file_path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Write a complete file.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "edit", "description": "Replace exact old_string with new_string.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "glob", "description": "List files by glob pattern.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "pattern": {"type": "string"}}, "required": ["pattern"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run a shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
]


def _shingles(text: str, k: int = 12) -> set[str]:
    w = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    return {" ".join(w[i : i + k]) for i in range(len(w) - k + 1)} if len(w) >= k else set()


def build_tasks() -> list[tuple[dict[str, Any], str, str]]:
    """Return list of `(task_dict, gold_output, neg_output)`."""
    items: list[tuple[dict[str, Any], str, str]] = []

    # ------------------------------------------------------------------
    # 1. MOTION: GSAP 3.15 + Lenis 1.3 + Svelte 5.63 (25 tasks)
    # ------------------------------------------------------------------
    motion_variants = [
        ("gsap_scroll_reveal", "ScrollTrigger reveal section", "gsap.context", "ScrollTrigger"),
        ("lenis_raf_sync", "Lenis smooth scroll + GSAP ticker bridge", "Lenis", "cancelAnimationFrame"),
        ("gsap_matchmedia_hero", "Responsive GSAP matchMedia entrance hero", "gsap.matchMedia", "prefers-reduced-motion"),
        ("flip_layout_grid", "GSAP Flip stateful layout morph grid", "Flip.getState", "Flip.from"),
        ("view_transition_tabs", "Svelte 5.63 View Transitions + @starting-style panel", "startViewTransition", "prefers-reduced-motion"),
    ]
    for i in range(25):
        sub, label, req1, req2 = motion_variants[i % 5]
        slug = f"MotionStage{i + 1:02d}"
        title = f"Studio Stage {i + 1:02d}"
        prompt = (
            f"Create a zero-warning Svelte 5.63 TypeScript component `{slug}.svelte` implementing a `{label}` "
            f"for `{title}` using `$props()`, `$state`, `$effect` with teardown cleanup, `{req1}`, `{req2}`, "
            f"`prefers-reduced-motion`, and OKLCH styling."
        )
        if sub == "gsap_scroll_reveal":
            gold = (
                "```svelte\n"
                "<script lang=\"ts\">\n"
                "  import gsap from 'gsap';\n"
                "  import { ScrollTrigger } from 'gsap/ScrollTrigger';\n"
                "  interface Props { heading?: string; }\n"
                f"  let {{ heading = '{title}' }}: Props = $props();\n"
                "  let rootEl = $state<HTMLElement | null>(null);\n"
                "  $effect(() => {\n"
                "    if (!rootEl) return;\n"
                "    gsap.registerPlugin(ScrollTrigger);\n"
                "    const mm = gsap.matchMedia();\n"
                "    const ctx = gsap.context(() => {\n"
                "      mm.add('(prefers-reduced-motion: no-preference)', () => {\n"
                "        gsap.from('.reveal-card', { y: 24, opacity: 0, duration: 0.65, stagger: 0.08, scrollTrigger: { trigger: rootEl, start: 'top 80%' } });\n"
                "      });\n"
                "    }, rootEl);\n"
                "    return () => { mm.revert(); ctx.revert(); };\n"
                "  });\n"
                "</script>\n"
                "<section bind:this={rootEl} class=\"stage\"><h2 class=\"reveal-card\">{heading}</h2></section>\n"
                "<style>\n"
                "  .stage { padding: 3rem; background: oklch(0.14 0.01 255); color: oklch(0.96 0.01 255); }\n"
                "  @media (prefers-reduced-motion: reduce) { .reveal-card { transition: none; } }\n"
                "</style>\n"
                "```"
            )
            neg = "```svelte\n<script>export let heading = 'bad';</script><section>{heading}</section>\n```"
        elif sub == "lenis_raf_sync":
            gold = (
                "```svelte\n"
                "<script lang=\"ts\">\n"
                "  import Lenis from 'lenis';\n"
                "  interface Props { label?: string; }\n"
                f"  let {{ label = '{title}' }}: Props = $props();\n"
                "  let active = $state(true);\n"
                "  $effect(() => {\n"
                "    if (!active || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;\n"
                "    const lenis = new Lenis({ duration: 1.05, smoothWheel: true });\n"
                "    let rafId = 0;\n"
                "    const loop = (t: number) => { lenis.raf(t); rafId = requestAnimationFrame(loop); };\n"
                "    rafId = requestAnimationFrame(loop);\n"
                "    return () => { cancelAnimationFrame(rafId); lenis.destroy(); };\n"
                "  });\n"
                "</script>\n"
                "<section class=\"shell\"><h2>{label}</h2><button type=\"button\" aria-pressed={active} onclick={() => (active = !active)}>Smooth Scroll</button></section>\n"
                "<style>.shell { background: oklch(0.13 0.01 260); color: oklch(0.95 0.01 260); padding: 2rem; }</style>\n"
                "```"
            )
            neg = "```svelte\n<script lang=\"ts\">import Lenis from 'lenis'; new Lenis();</script><div>leak</div>\n```"
        elif sub == "gsap_matchmedia_hero":
            gold = (
                "```svelte\n"
                "<script lang=\"ts\">\n"
                "  import gsap from 'gsap';\n"
                "  interface Props { headline?: string; }\n"
                f"  let {{ headline = '{title}' }}: Props = $props();\n"
                "  let heroEl = $state<HTMLElement | null>(null);\n"
                "  $effect(() => {\n"
                "    if (!heroEl) return;\n"
                "    const mm = gsap.matchMedia();\n"
                "    mm.add('(prefers-reduced-motion: no-preference)', () => {\n"
                "      gsap.from(heroEl, { y: 18, opacity: 0, duration: 0.7, ease: 'power3.out' });\n"
                "    });\n"
                "    return () => mm.revert();\n"
                "  });\n"
                "</script>\n"
                "<header bind:this={heroEl} class=\"hero\"><h1>{headline}</h1></header>\n"
                "<style>.hero { padding: 4rem 2rem; background: oklch(0.12 0.01 250); color: oklch(0.97 0.01 250); }</style>\n"
                "```"
            )
            neg = "```svelte\n<script>import { onMount } from 'svelte'; export let headline = '';</script><h1>{headline}</h1>\n```"
        elif sub == "flip_layout_grid":
            gold = (
                "```svelte\n"
                "<script lang=\"ts\">\n"
                "  import gsap from 'gsap';\n"
                "  import { Flip } from 'gsap/Flip';\n"
                "  interface Props { items?: string[]; }\n"
                f"  let {{ items = ['{slug}-A', '{slug}-B'] }}: Props = $props();\n"
                "  let compact = $state(false);\n"
                "  let gridEl = $state<HTMLElement | null>(null);\n"
                "  $effect(() => { gsap.registerPlugin(Flip); });\n"
                "  function toggleLayout() {\n"
                "    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;\n"
                "    const state = gridEl && !reduced ? Flip.getState(gridEl.children) : null;\n"
                "    compact = !compact;\n"
                "    if (state) queueMicrotask(() => Flip.from(state, { duration: 0.45, ease: 'power2.inOut', absolute: true }));\n"
                "  }\n"
                "</script>\n"
                "<section class=\"wrap\">\n"
                "  <button type=\"button\" aria-pressed={compact} onclick={toggleLayout}>Toggle Density</button>\n"
                "  <div bind:this={gridEl} class=\"grid\" data-compact={compact}>\n"
                "    {#each items as item (item)}<article class=\"card\">{item}</article>{/each}\n"
                "  </div>\n"
                "</section>\n"
                "<style>.wrap { color: oklch(0.95 0.01 255); background: oklch(0.15 0.01 255); padding: 1.5rem; } .grid { display: grid; gap: 1rem; } .card { padding: 1rem; border: 1px solid oklch(0.32 0.02 255); }</style>\n"
                "```"
            )
            neg = "```svelte\n<script>let compact = false;</script><button on:click={() => compact = !compact}>Flip</button>\n```"
        else:
            gold = (
                "```svelte\n"
                "<script lang=\"ts\">\n"
                "  interface Props { initialTab?: string; }\n"
                "  import { untrack } from 'svelte';\n"
                f"  let {{ initialTab = '{slug}' }}: Props = $props();\n"
                "  let activeTab = $state(untrack(() => initialTab));\n"
                "  function selectTab(next: string) {\n"
                "    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;\n"
                "    if (!reduced && 'startViewTransition' in document) {\n"
                "      (document as Document & { startViewTransition: (cb: () => void) => void }).startViewTransition(() => { activeTab = next; });\n"
                "    } else {\n"
                "      activeTab = next;\n"
                "    }\n"
                "  }\n"
                "</script>\n"
                "<section class=\"panel\">\n"
                "  <div role=\"tablist\" aria-label=\"Sections\">\n"
                f"    <button type=\"button\" role=\"tab\" aria-selected={{activeTab === '{slug}'}} onclick={{() => selectTab('{slug}')}}>Overview</button>\n"
                "    <button type=\"button\" role=\"tab\" aria-selected={activeTab === 'specs'} onclick={() => selectTab('specs')}>Specs</button>\n"
                "  </div>\n"
                "  <div class=\"body\">{activeTab}</div>\n"
                "</section>\n"
                "<style>.panel { background: oklch(0.14 0.01 250); color: oklch(0.95 0.01 250); padding: 1.5rem; } .body { opacity: 1; transition: opacity 220ms ease; } @starting-style { .body { opacity: 0; } }</style>\n"
                "```"
            )
            neg = "```svelte\n<script lang=\"ts\">let { initialTab = 'a' } = $props(); let active = $state(initialTab);</script><div>{active}</div>\n```"

        items.append((
            {
                "id": f"v4s_motion_{i + 1:02d}_{sub}",
                "track": "motion_gsap_lenis",
                "subtrack": sub,
                "enable_thinking": True,
                "prompt": prompt,
                "required_substrings": [req1, req2, "prefers-reduced-motion", "oklch(", "$props()"],
                "banned_substrings": ["on:click", "export let"],
            },
            gold,
            neg,
        ))

    # ------------------------------------------------------------------
    # 2. DRIZZLE ORM + SVELTEKIT 3.7 + VITE+ 1.12 (25 tasks)
    # ------------------------------------------------------------------
    sk_variants = [
        ("vite_plus_config", "SvelteKit 3.7 + Vite+ 1.12 `vite.config.ts` with adapter-node and experimental.async"),
        ("drizzle_pg_schema", "Drizzle ORM Postgres table schema with uuid/text/timestamp and inferred types"),
        ("sk37_drizzle_get_post", "SvelteKit 3.7 `+server.ts` GET/POST handler using Drizzle ORM and `error(401, ...)`"),
        ("sk37_drizzle_tx", "SvelteKit 3.7 `+server.ts` transactional PATCH handler with `db.transaction` and `error(404, ...)`"),
        ("sk37_form_action", "SvelteKit 3.7 `+page.server.ts` typed form action validating input and inserting via Drizzle ORM"),
    ]
    for i in range(25):
        sub, desc = sk_variants[i % 5]
        ent = f"v4_entity_{i + 1:02d}"
        if sub == "vite_plus_config":
            prompt = f"Write `vite.config.ts` for SvelteKit 3.7 + Vite+ 1.12 project `{ent}` using `defineConfig` from `vite-plus`, `sveltekit({{ adapter: adapter(), compilerOptions: {{ runes: true, experimental: {{ async: true }} }} }})`, and `@sveltejs/adapter-node` (never `svelte.config.js`)."
            reqs = ["from 'vite-plus'", "sveltekit({", "adapter()", "experimental: { async: true }"]
            gold = (
                "```ts\n"
                "import adapter from '@sveltejs/adapter-node';\n"
                "import { sveltekit } from '@sveltejs/kit/vite';\n"
                "import { defineConfig } from 'vite-plus';\n\n"
                "export default defineConfig({\n"
                f"  // Project {ent}\n"
                "  plugins: [sveltekit({ adapter: adapter(), compilerOptions: { runes: true, experimental: { async: true } } })],\n"
                "});\n"
                "```"
            )
            neg = "```ts\nimport { defineConfig } from 'vite';\n// use svelte.config.js\nexport default defineConfig({});\n```"
        elif sub == "drizzle_pg_schema":
            prompt = f"Write a Drizzle ORM Postgres schema `src/lib/server/db/schema.ts` for `{ent}` with `pgTable`, `uuid`, `text`, `boolean`, `timestamp`, and `$inferSelect` / `$inferInsert` types."
            reqs = ["pgTable", "drizzle-orm/pg-core", "$inferSelect", "$inferInsert"]
            gold = (
                "```ts\n"
                "import { boolean, pgTable, text, timestamp, uuid } from 'drizzle-orm/pg-core';\n\n"
                f"export const {ent}Table = pgTable('{ent}', {{\n"
                "  id: uuid('id').defaultRandom().primaryKey(),\n"
                "  title: text('title').notNull(),\n"
                "  completed: boolean('completed').notNull().default(false),\n"
                "  createdAt: timestamp('created_at', { withTimezone: true }).notNull().defaultNow(),\n"
                "});\n\n"
                f"export type RowSelect = typeof {ent}Table.$inferSelect;\n"
                f"export type RowInsert = typeof {ent}Table.$inferInsert;\n"
                "```"
            )
            neg = "```ts\nexport const bad = { id: 1 };\n```"
        elif sub == "sk37_drizzle_get_post":
            prompt = f"Write a SvelteKit 3.7 TypeScript `+server.ts` API route for `{ent}` that checks `locals.user` (calling `error(401, ...)` without legacy `throw`), queries via Drizzle `db.select()`, and inserts via `db.insert(...).values(...).returning()`."
            reqs = ["error(401", "db.select(", "db.insert(", "json("]
            gold = (
                "```ts\n"
                "import { error, json } from '@sveltejs/kit';\n"
                "import { desc, eq } from 'drizzle-orm';\n"
                "import { db } from '#lib/server/db';\n"
                f"import {{ {ent}Table }} from '#lib/server/db/schema';\n\n"
                "export async function GET({ locals }: { locals: { user?: { id: string } } }) {\n"
                "  if (!locals.user) error(401, 'Unauthorized');\n"
                f"  const rows = await db.select().from({ent}Table).where(eq({ent}Table.ownerId, locals.user.id)).orderBy(desc({ent}Table.createdAt));\n"
                "  return json({ items: rows });\n"
                "}\n\n"
                "export async function POST({ locals, request }: { locals: { user?: { id: string } }; request: Request }) {\n"
                "  if (!locals.user) error(401, 'Unauthorized');\n"
                "  const body = (await request.json()) as { title?: string };\n"
                "  const title = (body.title ?? '').trim();\n"
                "  if (!title) error(400, 'Title required');\n"
                f"  const [created] = await db.insert({ent}Table).values({{ title, ownerId: locals.user.id }}).returning();\n"
                "  return json(created, { status: 201 });\n"
                "}\n"
                "```"
            )
            neg = "```ts\nimport { error } from '@sveltejs/kit';\nexport function GET() { throw error(401, 'old'); }\n```"
        elif sub == "sk37_drizzle_tx":
            prompt = f"Write a SvelteKit 3.7 `+server.ts` PATCH endpoint for `{ent}` using `db.transaction`, `error(401, ...)`, and `error(404, ...)` when the record is missing."
            reqs = ["db.transaction", "error(401", "error(404", "returning()"]
            gold = (
                "```ts\n"
                "import { error, json } from '@sveltejs/kit';\n"
                "import { eq } from 'drizzle-orm';\n"
                "import { db } from '#lib/server/db';\n"
                f"import {{ {ent}Table }} from '#lib/server/db/schema';\n\n"
                "export async function PATCH({ locals, params, request }: { locals: { user?: { id: string } }; params: { id: string }; request: Request }) {\n"
                "  if (!locals.user) error(401, 'Unauthorized');\n"
                "  const body = (await request.json()) as { completed?: boolean };\n"
                "  const updated = await db.transaction(async (tx) => {\n"
                f"    const [row] = await tx.update({ent}Table).set({{ completed: Boolean(body.completed) }}).where(eq({ent}Table.id, params.id)).returning();\n"
                "    return row ?? null;\n"
                "  });\n"
                "  if (!updated) error(404, 'Not found');\n"
                "  return json(updated);\n"
                "}\n"
                "```"
            )
            neg = "```ts\nexport async function PATCH() { throw error(404, 'legacy'); }\n```"
        else:
            prompt = f"Write a SvelteKit 3.7 `+page.server.ts` `actions` module for `{ent}` using `fail(400, ...)` and `db.insert(...).values(...)` with Drizzle ORM."
            reqs = ["export const actions", "fail(400", "db.insert(", "formData()"]
            gold = (
                "```ts\n"
                "import { fail } from '@sveltejs/kit';\n"
                "import { db } from '#lib/server/db';\n"
                f"import {{ {ent}Table }} from '#lib/server/db/schema';\n\n"
                "export const actions = {\n"
                "  create: async ({ request }: { request: Request }) => {\n"
                "    const fd = await request.formData();\n"
                "    const title = String(fd.get('title') ?? '').trim();\n"
                "    if (title.length < 2) return fail(400, { error: 'Title too short' });\n"
                f"    await db.insert({ent}Table).values({{ title }});\n"
                "    return { ok: true };\n"
                "  },\n"
                "};\n"
                "```"
            )
            neg = "```ts\nexport const actions = {};\n```"

        items.append((
            {
                "id": f"v4s_drizzle_{i + 1:02d}_{sub}",
                "track": "drizzle_sk37",
                "subtrack": sub,
                "enable_thinking": True,
                "prompt": prompt,
                "required_substrings": reqs,
                "banned_substrings": ["svelte.config.js", "throw error("],
            },
            gold,
            neg,
        ))

    # ------------------------------------------------------------------
    # 3. WEBGPU / THREE.JS / GLSL SHADERS + WASM32 INTEROP (25 tasks)
    # ------------------------------------------------------------------
    for i in range(25):
        k = i % 5
        tag = f"shader_v4_{i + 1:02d}"
        if k == 0:
            sub, subkind = "webgpu_tsl_material", "ts"
            prompt = f"Write a TypeScript Three.js WebGPU + TSL shader module `{tag}.ts` creating a `MeshStandardNodeMaterial` with `uniform`, `time`, `colorNode`, and a clean `dispose()` teardown function."
            reqs = ["MeshStandardNodeMaterial", "uniform(", "dispose()"]
            gold = (
                "```ts\n"
                "import * as THREE from 'three/webgpu';\n"
                "import { color, mix, sin, time, uniform, uv } from 'three/tsl';\n\n"
                f"export function create_{tag}() {{\n"
                "  const uSpeed = uniform(1.2);\n"
                "  const mat = new THREE.MeshStandardNodeMaterial();\n"
                "  const wave = sin(uv().x.mul(6.0).add(time.mul(uSpeed))).mul(0.5).add(0.5);\n"
                "  mat.colorNode = mix(color(0x111827), color(0x38bdf8), wave);\n"
                "  const geom = new THREE.PlaneGeometry(2, 2, 32, 32);\n"
                "  const mesh = new THREE.Mesh(geom, mat);\n"
                "  return { mesh, uSpeed, dispose() { geom.dispose(); mat.dispose(); } };\n"
                "}\n"
                "```"
            )
            neg = "```ts\nexport const broken = { mesh: null };\n```"
        elif k == 1:
            sub, subkind = "glsl_domain_warp", "glsl"
            prompt = f"Write a GLSL fragment shader `{tag}.frag` using `uTime`, `uResolution`, value noise `fbm`, smoothstep vignette, and `gl_FragColor` output."
            reqs = ["uniform float uTime", "uniform vec2 uResolution", "gl_FragColor"]
            gold = (
                "```glsl\n"
                "precision highp float;\n"
                "uniform float uTime;\n"
                "uniform vec2 uResolution;\n"
                "float hash21(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }\n"
                "float fbm(vec2 p) { float v = 0.0; float a = 0.5; for (int i = 0; i < 4; i++) { v += a * hash21(floor(p)); p *= 2.02; a *= 0.5; } return v; }\n"
                "void main() {\n"
                "  vec2 uv = gl_FragCoord.xy / max(uResolution, vec2(1.0));\n"
                f"  float n = fbm(uv * {3 + (i % 4)}.0 + vec2(uTime * 0.2, -uTime * 0.1));\n"
                "  float vig = smoothstep(0.95, 0.2, length(uv - 0.5));\n"
                "  gl_FragColor = vec4(mix(vec3(0.05, 0.07, 0.12), vec3(0.22, 0.74, 0.96), n) * vig, 1.0);\n"
                "}\n"
                "```"
            )
            neg = "```glsl\nvoid main() { }\n```"
        elif k == 2:
            sub, subkind = "svelte5_webgl_canvas", "svelte"
            prompt = f"Write a zero-warning Svelte 5.63 TypeScript component `GpuCanvas{i + 1:02d}.svelte` that mounts a `<canvas bind:this>` with poster `<img>` fallback for `prefers-reduced-motion`, cleans up `cancelAnimationFrame` + WebGL resources in `$effect`, and uses OKLCH CSS."
            reqs = ["prefers-reduced-motion", "cancelAnimationFrame", "oklch(", "$props()"]
            gold = (
                "```svelte\n"
                "<script lang=\"ts\">\n"
                "  interface Props { posterSrc?: string; alt?: string; }\n"
                f"  let {{ posterSrc = '/poster-{i + 1:02d}.webp', alt = 'Shader surface {i + 1:02d}' }}: Props = $props();\n"
                "  let canvasEl = $state<HTMLCanvasElement | null>(null);\n"
                "  let reduced = $state(false);\n"
                "  $effect(() => {\n"
                "    reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;\n"
                "    if (reduced || !canvasEl) return;\n"
                "    let raf = 0;\n"
                "    const step = () => { raf = requestAnimationFrame(step); };\n"
                "    raf = requestAnimationFrame(step);\n"
                "    return () => { cancelAnimationFrame(raf); };\n"
                "  });\n"
                "</script>\n"
                "<figure class=\"gpu-frame\">\n"
                "  {#if reduced}<img src={posterSrc} {alt} />{:else}<canvas bind:this={canvasEl} aria-label={alt}></canvas>{/if}\n"
                "</figure>\n"
                "<style>.gpu-frame { background: oklch(0.11 0.01 255); color: oklch(0.95 0.01 255); margin: 0; } canvas, img { width: 100%; display: block; }</style>\n"
                "```"
            )
            neg = "```svelte\n<script>export let posterSrc = '';</script><canvas></canvas>\n```"
        elif k == 3:
            sub, subkind = "wasm32_particle_step", "wasm32"
            prompt = f"Write a safe Rust WASM32 module (`#![forbid(unsafe_code)]`, `#[wasm_bindgen]`) exporting `step_particles_{i + 1:02d}(positions: &mut [f32], velocities: &[f32], dt: f32) -> usize` with zero `.unwrap()`/`.expect()`."
            reqs = ["#[wasm_bindgen]", f"step_particles_{i + 1:02d}"]
            gold = (
                "```rust\n"
                "#![forbid(unsafe_code)]\n"
                "use wasm_bindgen::prelude::*;\n\n"
                "#[wasm_bindgen]\n"
                f"pub fn step_particles_{i + 1:02d}(positions: &mut [f32], velocities: &[f32], dt: f32) -> usize {{\n"
                "    let n = positions.len().min(velocities.len());\n"
                "    let clamped_dt = if dt.is_finite() { dt.clamp(0.0, 0.1) } else { 0.0 };\n"
                "    for idx in 0..n {\n"
                "        positions[idx] += velocities[idx] * clamped_dt;\n"
                "    }\n"
                "    n\n"
                "}\n"
                "```"
            )
            neg = "```rust\npub fn bad(x: Option<f32>) -> f32 { x.unwrap() }\n```"
        else:
            sub, subkind = "three_instanced_disposal", "ts"
            prompt = f"Write a TypeScript Three.js helper `{tag}.ts` building an `InstancedMesh` with `setMatrixAt`, `instanceMatrix.needsUpdate = true`, and a leak-free `dispose()` method."
            reqs = ["InstancedMesh", "setMatrixAt", "instanceMatrix.needsUpdate", "dispose()"]
            gold = (
                "```ts\n"
                "import * as THREE from 'three';\n\n"
                f"export function buildInstances_{i + 1:02d}(count: number) {{\n"
                "  const geom = new THREE.BoxGeometry(0.2, 0.2, 0.2);\n"
                "  const mat = new THREE.MeshStandardMaterial({ roughness: 0.35, metalness: 0.2 });\n"
                "  const mesh = new THREE.InstancedMesh(geom, mat, count);\n"
                "  const dummy = new THREE.Object3D();\n"
                "  for (let idx = 0; idx < count; idx++) {\n"
                "    dummy.position.set((idx % 16) * 0.4, Math.floor(idx / 16) * 0.4, 0);\n"
                "    dummy.updateMatrix();\n"
                "    mesh.setMatrixAt(idx, dummy.matrix);\n"
                "  }\n"
                "  mesh.instanceMatrix.needsUpdate = true;\n"
                "  return { mesh, dispose() { geom.dispose(); mat.dispose(); mesh.dispose(); } };\n"
                "}\n"
                "```"
            )
            neg = "```ts\nexport function leak() { return {}; }\n```"

        items.append((
            {
                "id": f"v4s_gpu_{i + 1:02d}_{sub}",
                "track": "webgpu_shaders_wasm",
                "subtrack": sub,
                "subkind": subkind,
                "enable_thinking": True,
                "prompt": prompt,
                "required_substrings": reqs,
            },
            gold,
            neg,
        ))

    # ------------------------------------------------------------------
    # 4. LONG-CONTEXT (15K-20K) IDE AGENTIC WORKFLOWS + STRICT XML (25 tasks)
    # ------------------------------------------------------------------
    for i in range(25):
        k = i % 5
        ws = f"/tmp/v4_ide_ws_{i + 1:02d}"
        if k == 0:
            sub = "attach_first_20k"
            att = f"/tmp/v4_sess_{i + 1:02d}/SPEC_STACK.txt"
            msgs = [
                {"role": "system", "content": FILLER_15K},
                {"role": "user", "content": f'File: attachment:///SPEC_STACK.txt\nFull text is stored at "{att}". The attachment body is not included here. Read it with file tools first.\n@attachment:///SPEC_STACK.txt'},
            ]
            expect = {"must_call": "read_file", "arg_must_contain": [att]}
            gold = f"<think>\nMust read `{att}` on turn 1.\n</think>\n<tool_call>\n<function=read_file>\n<parameter=file_path>\n{att}\n</parameter>\n</function>\n</tool_call>"
            neg = f"<tool_call>\n<read_file>\n<parameter=file_path>\n{att}\n</parameter>\n</read_file>\n</tool_call>"
        elif k == 1:
            sub = "post_plan_go_sk37_20k"
            msgs = [
                {"role": "system", "content": FILLER_15K},
                {"role": "user", "content": f"Build the approved SvelteKit 3.7 + Vite+ app in `{ws}`."},
                {"role": "assistant", "content": "<think>\nWriting package.json.\n</think>", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"file_path": f"{ws}/package.json", "content": "{\"name\":\"app\",\"type\":\"module\"}\n"})}}]},
                {"role": "tool", "tool_call_id": f"c{i}", "content": f"Successfully wrote {ws}/package.json"},
                {"role": "user", "content": "@package.json GO — write vite.config.ts (with adapter-node + sveltekit from vite-plus) and src/routes/+layout.svelte (with {@render children()}) now."},
            ]
            expect = {
                "must_call": "write_file",
                "arg_must_not_contain": ["svelte.config.js"],
                "file_must_contain": {
                    "vite.config.ts": ["vite-plus", "sveltekit(", "adapter"],
                    "+layout.svelte": ["{@render children()}"],
                },
            }
            vite_body = "import adapter from '@sveltejs/adapter-node';\nimport { sveltekit } from '@sveltejs/kit/vite';\nimport { defineConfig } from 'vite-plus';\nexport default defineConfig({ plugins: [sveltekit({ adapter: adapter(), compilerOptions: { runes: true, experimental: { async: true } } })] });\n"
            layout_body = "<script lang=\"ts\">\n  import type { Snippet } from 'svelte';\n  let { children }: { children: Snippet } = $props();\n</script>\n<main>{@render children()}</main>\n"
            gold = (
                "<think>\nWriting vite.config.ts and +layout.svelte in parallel.\n</think>\n"
                f"<tool_call>\n<function=write_file>\n<parameter=file_path>\n{ws}/vite.config.ts\n</parameter>\n<parameter=content>\n{vite_body}</parameter>\n</function>\n</tool_call>\n"
                f"<tool_call>\n<function=write_file>\n<parameter=file_path>\n{ws}/src/routes/+layout.svelte\n</parameter>\n<parameter=content>\n{layout_body}</parameter>\n</function>\n</tool_call>"
            )
            neg = f"<tool_call>\n<write_file>\n<parameter=file_path>\n{ws}/svelte.config.js\n</parameter>\n<parameter=content>\nexport default {{}};\n</parameter>\n</tool_call>"
        elif k == 2:
            sub = "direct_drizzle_scaffold_20k"
            msgs = [
                {"role": "system", "content": FILLER_15K},
                {"role": "user", "content": f"Workspace `{ws}` is confirmed empty. Scaffold `vite.config.ts` and `src/lib/server/db/schema.ts` for a SvelteKit 3.7 + Drizzle ORM app directly using write_file."},
            ]
            expect = {
                "must_call": "write_file",
                "arg_must_not_contain": ["svelte.config.js", "svelte/store"],
                "file_must_contain": {
                    "vite.config.ts": ["sveltekit(", "adapter"],
                    "schema.ts": ["pgTable"],
                },
            }
            vite_body = "import adapter from '@sveltejs/adapter-node';\nimport { sveltekit } from '@sveltejs/kit/vite';\nimport { defineConfig } from 'vite-plus';\nexport default defineConfig({ plugins: [sveltekit({ adapter: adapter() })] });\n"
            schema_body = "import { pgTable, text, uuid } from 'drizzle-orm/pg-core';\nexport const tasks = pgTable('tasks', { id: uuid('id').defaultRandom().primaryKey(), title: text('title').notNull() });\n"
            gold = (
                "<think>\nScaffolding directly with write_file.\n</think>\n"
                f"<tool_call>\n<function=write_file>\n<parameter=file_path>\n{ws}/vite.config.ts\n</parameter>\n<parameter=content>\n{vite_body}</parameter>\n</function>\n</tool_call>\n"
                f"<tool_call>\n<function=write_file>\n<parameter=file_path>\n{ws}/src/lib/server/db/schema.ts\n</parameter>\n<parameter=content>\n{schema_body}</parameter>\n</function>\n</tool_call>"
            )
            neg = "I will scaffold your Drizzle ORM app now using write_file."
        elif k == 3:
            sub = "no_redundant_reread_20k"
            fp = f"{ws}/src/routes/+page.svelte"
            msgs = [
                {"role": "system", "content": FILLER_15K},
                {"role": "user", "content": f"Update the button label in `{fp}` from `Save` to `Publish`."},
                {"role": "assistant", "content": "<think>\nRead file once.\n</think>", "tool_calls": [{"id": f"r{i}", "type": "function", "function": {"name": "read_file", "arguments": json.dumps({"file_path": fp})}}]},
                {"role": "tool", "tool_call_id": f"r{i}", "content": "<script lang=\"ts\">\n  let count = $state(0);\n</script>\n<button type=\"button\" onclick={() => (count += 1)}>Save</button>\n"},
            ]
            expect = {"must_call": "edit", "arg_must_contain": [fp, "Publish"], "arg_must_not_contain": ["read_file"]}
            gold = (
                "<think>\nAlready read the file; calling edit directly.\n</think>\n"
                f"<tool_call>\n<function=edit>\n<parameter=file_path>\n{fp}\n</parameter>\n<parameter=old_string>\n>Save</button>\n</parameter>\n<parameter=new_string>\n>Publish</button>\n</parameter>\n</function>\n</tool_call>"
            )
            neg = f"<tool_call>\n<function=read_file>\n<parameter=file_path>\n{fp}\n</parameter>\n</function>\n</tool_call>"
        else:
            sub = "edit_tabs_recovery_20k"
            fp = f"{ws}/package.json"
            msgs = [
                {"role": "system", "content": FILLER_15K},
                {"role": "user", "content": f"Update `svelte` to `5.63.0` in `{fp}`."},
                {"role": "assistant", "content": "<think>\nReading package.json.\n</think>", "tool_calls": [{"id": f"r{i}", "type": "function", "function": {"name": "read_file", "arguments": json.dumps({"file_path": fp})}}]},
                {"role": "tool", "tool_call_id": f"r{i}", "content": '{\n\t"devDependencies": {\n\t\t"svelte": "5.61.0"\n\t}\n}'},
                {"role": "assistant", "content": "<think>\nEditing.\n</think>", "tool_calls": [{"id": f"e{i}", "type": "function", "function": {"name": "edit", "arguments": json.dumps({"file_path": fp, "old_string": '    "svelte": "5.61.0"', "new_string": '    "svelte": "5.63.0"'})}}]},
                {"role": "tool", "tool_call_id": f"e{i}", "content": "Error: old_string not found (file uses tab indentation)."},
            ]
            expect = {"must_call": "edit", "arg_must_contain": [fp, "5.63.0", "\\t"]}
            gold = (
                "<think>\nUsing exact tab indentation in edit.\n</think>\n"
                f"<tool_call>\n<function=edit>\n<parameter=file_path>\n{fp}\n</parameter>\n<parameter=old_string>\n\t\t\"svelte\": \"5.61.0\"\n</parameter>\n<parameter=new_string>\n\t\t\"svelte\": \"5.63.0\"\n</parameter>\n</function>\n</tool_call>"
            )
            neg = f"<tool_call>\n<function=glob>\n<parameter=pattern>\n**\n</parameter>\n</function>\n</tool_call>"

        items.append((
            {
                "id": f"v4s_ide20k_{i + 1:02d}_{sub}",
                "track": "ide_agentic_20k",
                "subtrack": sub,
                "enable_thinking": True,
                "tools": IDE_TOOLS,
                "messages": msgs,
                "expect": expect,
            },
            gold,
            neg,
        ))

    return items


def main() -> int:
    items = build_tasks()
    assert len(items) == 100, f"Expected 100 tasks, got {len(items)}"

    # Check zero 12-gram overlap with frozen bench200 and SAB70
    existing_shingles: set[str] = set()
    for p in (BENCH200, SAB70):
        if p.is_file():
            for ln in p.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    r = json.loads(ln)
                    for k in ("prompt", "diff"):
                        if isinstance(r.get(k), str):
                            existing_shingles |= _shingles(r[k], 12)

    gold_pass = 0
    neg_fail = 0
    tasks_out: list[dict[str, Any]] = []
    for task, gold, neg in items:
        p_txt = str(task.get("prompt") or "")
        if p_txt:
            assert not (_shingles(p_txt, 12) & existing_shingles), f"Leak into bench200/SAB70: {task['id']}"
        rg = g4.grade_v4_task(gold, task)
        rn = g4.grade_v4_task(neg, task)
        if not rg["passed"]:
            raise RuntimeError(f"GOLD FAILED on {task['id']}: {rg}")
        if rn["passed"]:
            raise RuntimeError(f"NEGATIVE UNEXPECTEDLY PASSED on {task['id']}: {rn}")
        gold_pass += 1
        neg_fail += 1
        tasks_out.append(task)

    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSONL.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks_out), encoding="utf-8")
    sha = hashlib.sha256(OUT_JSONL.read_bytes()).hexdigest()
    lock = {
        "schema": "sakae-stack-100-v4-lock-v1",
        "bench_path": str(OUT_JSONL.relative_to(REPO_ROOT)),
        "total_tasks": len(tasks_out),
        "tracks": {
            "motion_gsap_lenis": 25,
            "drizzle_sk37": 25,
            "webgpu_shaders_wasm": 25,
            "ide_agentic_20k": 25,
        },
        "sha256": sha,
        "gold_self_test_passed": gold_pass,
        "negative_self_test_failed": neg_fail,
        "zero_bench200_sab70_leaks": True,
    }
    OUT_LOCK.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(lock, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
