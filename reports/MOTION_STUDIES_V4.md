# V4 motion studies

[Try the three studies offline](kinetic_gallery.html). Use the browser’s Back button to return to the index. These are reference implementations in the training data. Their scores do not measure what a trained model would generate.

| Study | Art direction | Evidence from the recorded production build |
| --- | --- | --- |
| [Estuary](../pipeline/v4_motion_studies/Estuary.svelte) | A two-ink tide print. Scroll up and down through contours that share a time coordinate with the tide reading. | Seven distinct states in each of nine browser and width combinations. Reversing to the earlier position restored the same SVG. Reduced motion snaps to three positions. |
| [Luminaire](../pipeline/v4_motion_studies/Luminaire.svelte) | Studio lighting on a 38-leaf paper lamp. Open its shade with the arrow keys, Home and End. | Chromium reported 23–36 distinct aperture readings per opening, monotonic travel and exact settlement at 90°. Five context loss and restoration trials passed. Five additional trials exercised the SVG version, including Firefox and WebKit. |
| [Pressing](../pipeline/v4_motion_studies/Pressing.svelte) | A vinyl catalogue with changing stock colors and a moving rosette. Pick another sleeve partway through a turn. | Nine browser and width combinations produced 18–19 sampled playhead positions in the first 290 ms. The label, pressed state and disc settled together when interrupted. |

These readings count sampled states. They do not establish frame rate on a phone. The [34-trial record](v4_kinetic.json) covers 28 positive trials and six defects. All six defects were detected. Fifteen normal Chromium runs reported zero violations for the selected automated axe checks. Desktop browsers at narrow widths simulate mobile layouts. Physical-device performance, screen-reader review and subjective quality still require separate evidence.

The release adds twelve supervised examples. Each design has an art-direction response, a complete component with four reference frames, and two exact repairs. The [builder](../pipeline/v4_kinetic.py) verifies sources, frame hashes, negative controls and patch round trips. The [browser driver](../pipeline/v4_motion_studies/verify.cjs) tests the production bundle.

## What to look for in a new design

1. Cover the title and change the palette. Check whether the mechanism still belongs to the brief. A tide should reverse with scroll. A light should change how its surfaces catch light.
2. Stop at an awkward intermediate frame. Read the heading, identify the active control and find a way back. Look for clipped letterforms, lost focus, visual jumps, occlusion or imbalance.
3. Reverse direction rapidly, change the motion preference while moving, then remove the component. Verify that the state, interaction and visual endpoint agree.
4. Ask a reviewer who cannot see model identities to compare novel responses on unseen briefs. Preserve all examples and count a failure when a required action cannot be completed. The existing [matched evaluation](../evals/v4_matched.py) checks the review records.

The reduced-motion checks follow [W3C guidance on interaction-triggered animation](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html). The 3D study uses [Three.js resource disposal](https://threejs.org/manual/pages/how-to-dispose-of-objects.html). The catalogue stops prior tweens with [GSAP kill](https://gsap.com/docs/v3/GSAP/Tween/kill%28%29/). The [release pins](../toolchains/v4/versions.json) and [registry evidence](v4_registry_versions.json) record the December 31, 2026 cutoff.
