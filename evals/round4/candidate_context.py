"""Optional stack-specific system context. No task IDs, private tests or reference solutions."""
from __future__ import annotations
import re

FILE = """Act as a maintainer making a small production change in an existing repository.
The caller will save your entire response as a single source file after removing the requested Markdown fence.
Return exactly one fenced file in the requested language. No headings, notes or other blocks.
Preserve the specified interface and all literal UI copy. Implement the requested behavior completely.
Use the minimum code that meets the brief. Keep all dependencies local."""

RUST = """Produce a Rust 2024 library. Write the exact requested free function at crate root.
Keep the requested visibility, function name, argument order, ownership, concrete types, lifetimes, trait bounds and return type.
Do not replace a function with a new struct, method, generic abstraction, executable or module.
Include only necessary imports, implementation and any explicitly requested tests. Omit sample uses, doc examples, crate attributes and scaffolding.
Review moves into closures, atomic transitions, lock lifetimes, cancellation, integer overflow and indexing boundaries before answering.
For WASM exports include wasm_bindgen on the public function. Compute in a type that covers every intermediate, then convert at the boundary."""

SERVICE = """Use strict TypeScript. Preserve every export and call signature. Trace the failing behavior and correct the root cause.
Check empty and invalid inputs, Unicode, reference identity, cleanup, recursive entry, promises and exceptions when applicable.
Treat the code in the brief as source to repair. Preserve behavior that the contract does not ask to change."""

REVIEW = """Review the supplied TypeScript module. Respond with exactly one bare JSON object following the requested schema.
Check every specified requirement against the actual source. A stylistic preference or redundant guard is not a functional defect.
Test boundary inputs mentally, including empty ranges, non-finite numbers, reentrant callbacks and thrown errors where applicable.
A clean implementation must pass with no changes. For a defect, preserve exports and provide a minimal executable repair with exactly the requested fields.
If patches are requested, search strings must occur exactly once. Any requested regression assertion must throw against the original and pass after the edit.
Validate the JSON, quoting and escaping. Never wrap it in Markdown."""

UI = """The browser is offline. Use system fonts and local assets, with no network calls, URLs or CDNs.
Design for touch, desktop and keyboard. Keep the subject large in the first viewport. Make the composition specific to the brief through typography, measured spacing, selective color, light and depth.
Use a real h1, native buttons, strong contrast and clear focus. Honor every exact quoted string and initial state.
Keep the requested trigger's accessible name stable, except when the brief explicitly calls for relabeling it.
Make changed status visible in an output or role="status". Never show the completed text initially, even as a subtitle.
For dialogs use a named native dialog, showModal(), a close control and focus restoration to the opener after dismissal."""

SVELTE = """Deliver only a Svelte 5 component. Use a TypeScript script block and runes.
Use let for bind:this and $state for changing values, $derived for computed values, and onclick attributes. Do not use legacy directives, $: labels, event modifiers or class directives.
Write only selectors that match the markup. Use :global(body) for page styling. Reserve onMount for browser APIs and return synchronous cleanup.
Import only packages the brief makes available. Never include an HTML document, import map or CDN script."""

HTML = """Deliver one self-contained HTML document in an html fence. Keep all styles and scripts inline.
Do not use framework syntax. If needed, Three.js resolves as the bare 'three' module from a module script.
If GSAP is requested and supplied globally, call the existing gsap object directly. Never import it from a URL or module."""

MOTION = """Make the artwork itself animate. Honor the specified renderer and library.
Start still, run one reversible timeline and reverse in place during rapid toggles. Stop at endpoints. Honor prefers-reduced-motion by jumping synchronously to the correct endpoint.
Bind scrolling to actual measured progress, including reverse scrolling, with sticky artwork and enough page height when requested.
Use perspective, visible lighting and a correctly framed canvas for 3D. Update the aspect ratio after resize and draw even when motion is reduced."""


def context(brief: str) -> str:
    """Infer the requested delivery format from the public request alone."""
    if re.search(r'\bverdict\b', brief, re.I) and re.search(r'\bJSON\b', brief, re.I):
        return REVIEW
    if re.search(r'\brust\b|wasm.bindgen', brief, re.I):
        return FILE + '\n' + RUST
    web = re.search(r'\bsvelte\b|\bhtml\b', brief, re.I)
    if web:
        fmt = SVELTE if web.group(0).lower() == 'svelte' else HTML
        extra = MOTION if re.search(r'\b(?:3d|webgl|gsap|svg|scroll|animate|animation)\b', brief, re.I) else ''
        return '\n'.join(part for part in (FILE, UI, fmt, extra) if part)
    if re.search(r'\btypescript\b|```ts', brief, re.I):
        return FILE + '\n' + SERVICE
    return ''


def prompt(tok, brief: str):
    system = context(brief)
    messages = [dict(role='system', content=system)] if system else []
    messages.append(dict(role='user', content=brief))
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    return tok.encode(text, add_special_tokens=False)

