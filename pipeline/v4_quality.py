"""V4 corpus invariants and independent tasks."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prompt(row):
    return "\n".join(str(m['content']) for m in row['messages'] if m['role']=='user').strip()


def normalized(text):
    return re.sub(r"\d+", "#", text)


def family(row):
    return normalized(json.dumps(row['messages'],sort_keys=True,ensure_ascii=False))


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image_manifest(root):
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Missing or symlinked image directory')
    result={}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError(f"Symlinked image path {path}")
        if path.is_file():
            result[str(path.relative_to(root))]=fingerprint(path)
    if not result:
        raise ValueError('Empty image directory')
    return result


def verify_inputs(data, bank):
    receipt=json.loads((data/'V4_APEX_CORPUS_RECEIPT.json').read_text())
    for key,path in [('train',data/'sft_train.jsonl'),('valid',data/'sft_valid.jsonl'),
                     ('dpo',data/'dpo_v4_train.jsonl'), ('rlvr',bank)]:
        if path.is_symlink() or fingerprint(path)!=receipt[key+'_sha256']:
            raise ValueError(f'{key} SHA mismatch')
    if image_manifest(data/'vlm_images')!=receipt['images']:
        raise ValueError('Image content mismatch')
    for key in ['train','valid']:
        audit=receipt['post_audit_'+key]
        if audit['passed'] is not True or audit['sha256']!=receipt[key+'_sha256']:
            raise ValueError(f'{key} audit failed')
    return receipt


def apply_patch(msg, obj):
    original=msg.split('```\n',1)[1].rsplit('\n```',1)[0]
    patch,=obj['patches']
    finding,=obj['findings']
    if (patch['file'] != finding['file'] or f"`{patch['file']}`" not in msg or
        original.count(patch['search'])!=1 or patch['search']==patch['replace']):
        raise ValueError("Invalid patch destination or nonunique search")
    i=finding['line']-1
    if not 0<=i<len(original.splitlines()) or finding['evidence'] not in original.splitlines()[i]:
        raise ValueError('Wrong line for evidence')
    return original.replace(patch['search'],patch['replace'])


def independent_examples():
    """Hand-authored holdouts use different behavior from generator templates."""
    cases=[
        ('rust_budget','rust','Use checked arithmetic to reject over-budget debits, and test both the exact limit and an overdraft.',
         '''#![forbid(unsafe_code)]
pub fn debit(budget: u64, amount: u64) -> Option<u64> { budget.checked_sub(amount) }
#[test]
fn edges() {
    assert_eq!(debit(5, 5), Some(0));
    assert_eq!(debit(0, 1), None);
}'''),
        ('rust_utf8','rust','Take a UTF-8 string prefix under a byte limit without cutting through a code point. Test a two-byte character.',
         '''#![forbid(unsafe_code)]
pub fn preview(s: &str, n: usize) -> &str { &s[..s.floor_char_boundary(n.min(s.len()))] }
#[test]
fn unicode() { assert_eq!(preview("éa", 1), ""); assert_eq!(preview("éa", 2), "é"); }'''),
        ('archive','svelte','Build an accessible inline archive confirmation. Give the user a way back before committing.',
         '''<script lang="ts">
  let { onArchive }: { onArchive: () => void } = $props();
  let pending = $state(false);
</script>
{#if pending}
  <p role="status">Archive this project?</p>
  <button type="button" onclick={() => pending = false}>Cancel</button>
  <button type="button" onclick={() => { pending = false; onArchive(); }}>Confirm archive</button>
{:else}
  <button type="button" onclick={() => pending = true}>Archive</button>
{/if}'''),
        ('range','ts','Parse a nonnegative integer query parameter. Reject null, exponent notation and unsafe integers.',
         '''export function parseOffset(value: string | null): number | null {
  if (value === null || !/^[0-9]+$/.test(value)) return null;
  const n = Number(value);
  return Number.isSafeInteger(n) ? n : null;
}''')]
    return [{'id':'v4_holdout_'+key, 'pillar':'independent_'+lang,'mode':'instruct',
             'messages':[{'role':'user','content':q},{'role':'assistant','content':f'```{lang}\n{a}\n```'}]}
            for key,lang,q,a in cases]


def interface_examples():
    specs={
      'Dispatch': ('Build a Svelte rail departure picker for Bern with three routes, independent saves, keyboard focus and reduced motion. Pair a restrained serif timetable with a full bleed illustrated Swiss railway poster. Animate the train across the viaduct on selection.', 'A keyed SVG train enters only when the departure changes. Derive saved state from the selected route and keep controls usable without motion.'),
      'Pulse':('Design a precise, dark Svelte traffic monitor with a mint area chart. Animate the current samples into each time range, calculate metrics from data, offer keyboard exploration and support reduced motion.','Interpolate the samples and cursor together. Native range input provides focus and keyboard navigation.'),
      'Optic':('Create an interactive responsive Svelte 5 camera product story using Three.js and GSAP ScrollTrigger. Model physical lens groups, studio lighting and two finishes. Explode the optics reversibly as the visitor scrolls, add rotation controls, support reduced motion, a WebGL fallback and release GPU resources on unmount.','Drive all optical elements from absolute scroll progress so direction changes cannot drift. Render on demand, preserve vertical touch scrolling and offer direct chapter navigation.'),
      'Recovery': ('Build a responsive Svelte save form for project names. Handle failure and retry without losing a draft, prevent duplicate submissions and cancel on unmount. Announce status to assistive technology.', 'Use one request controller per submission. Keep the text intact on rejection and prevent concurrent submits.'),
    }
    rows=[]
    for key,(q,reason) in specs.items():
        code=(ROOT/'pipeline/v4_examples'/f'{key}.svelte').read_text().strip()
        rows.append({'id':'v4_ui_'+key,'mode':'think','pillar':'ui_interaction',
                     'messages':[{'role':'user','content':q},{'role':'assistant','reasoning_content':reason,'content':f'```svelte\n{code}\n```'}]})
        for i,(good,bug,issue,check) in enumerate(repairs()[key]):
            if code.count(good)!=1 or code.replace(good,bug).count(bug)!=1:
                raise ValueError(good)
            rows.append({'id':f'v4_fix_{key}_{i}','mode':'instruct','pillar':'ui_repair',
                'messages':[{'role':'user','content':f'{issue} Give the exact replacement and a regression check.\n```svelte\n{code.replace(good,bug)}\n```'},
                            {'role':'assistant','content':f'Replace `{bug}` with `{good}`. {check}'}]})
    return rows


def repairs():
    """Real edits to verified components. The negative controls can compile and still be wrong."""
    return {
        "Optic":[
            ("part.position.z=starts[i]+eased*i*.62","part.position.z+=eased*i*.62","The lens drifts farther away on every direction change.","Scrub to the end and back twice. The front ring must return to z = 1.62 at the start and 2.86 halfway through each pass."),
            ("Math.min(1.84/w,1.41/h)","Math.max(1.84/w,1.41/h)","The exploded view clips at its right edge despite no page overflow.","Project all part bounds at five progress values. Keep the horizontal extent below 0.93 in normalized device coordinates at each stop."),
            ("media.revert();watch.disconnect();resize.disconnect();cancelAnimationFrame(frame);","watch.disconnect();","A detached canvas still receives work after navigation.","Remove the view during a scroll. Check that the trigger, resize observer and pending animation frame are released."),
            ("touch-action:pan-y","touch-action:none","Vertical swipes on the 3D viewer trap the phone page.","Start a vertical swipe over the canvas and verify scrolling. A horizontal drag should still rotate it."),
            ("if(gone) return;","if(failed) return;","Switching pages before the imports resolve creates an orphan renderer.","Delay the Three.js import, unmount and then resolve the import. Verify that no renderer is created."),
            ("Math.min(1.75,window.devicePixelRatio)","window.devicePixelRatio*2","The GPU allocates a very large buffer on high-density screens.","Test at DPR 3 and check that the backing width is at most 1.75 times the canvas CSS width."),
            ("if(!gone && !frame && visible) frame=requestAnimationFrame(draw)","if(!gone) frame=requestAnimationFrame(draw)","Rapid input schedules a separate render for every event, even offscreen.","Trigger multiple inputs within one frame and check for one render. Move the canvas offscreen and check for zero additional renders.")
        ],
        "Pulse":[
            ("duration:prefersReducedMotion.current ? 0 : 420","duration:420","The graph morphs despite a reduced-motion preference.","Switch periods under reduced motion. The chart should settle in a single update."),
            ("samples.current[focus]*2.55","current[focus]*2.55","The cursor jumps ahead of the graph when the filter changes.","Change ranges during a tween and verify the marker stays on the interpolated line."),
            ("current.reduce((a,b)=>a+b)*10","series[0].reduce((a,b)=>a+b)*10","The request count stays fixed when the interval changes.","Check the total against the new series after selecting each time range."),
            ("bind:value={focus}","value={18}","Keyboard changes move the range but the data readout never updates.","Focus the slider, switch to 30 days and press End. The readout should report 960 requests.")
        ],
        "Dispatch":[
            ("saved.includes(chosen.code)","saved.includes(journeys[0].code)","Saving one departure marks other trips saved.","Save the first route, switch to the second and verify that only the first is saved."),
            ("(prefers-reduced-motion:no-preference)","(prefers-reduced-motion:reduce)","Only users requesting reduced motion see the animation.","Enable reduced motion and verify the train is visible without any animation."),
            ("grid-template-columns:minmax(0,1fr)","grid-template-columns:40rem 40rem","The timetable overflows on small phones.","At 320 CSS pixels, confirm the poster and routes stack with no horizontal scroll.")
        ],
        "Recovery":[
            ("status = 'failed';","status = 'saved'; // on rejection","A save failure is reported as success.","Reject the first request. Check the original draft, retry, then confirm success."),
            ("return () => request?.abort();","return () => {};","The request continues when the form is removed.","Unmount during submission and verify that the signal was aborted."),
            ("disabled={!name.trim() || status === 'saving'}","disabled={false}","The button stays active during a save.","Attempt two submits before the first resolves. Verify one request and a disabled control.")
        ]
    }


def preference_repairs():
    pairs=[]
    for key,items in repairs().items():
        code=(ROOT/'pipeline/v4_examples'/f'{key}.svelte').read_text().strip()
        for i,(good,bug,issue,check) in enumerate(items):
            # Match reasoning style so preferences depend on concrete implementation.
            def answer(candidate):
                return f'<think>\n{check}\n</think>\n```svelte\n{candidate}\n```'
            pairs.append({'category':'svelte5_sk37_canon','id':f'dpo_ui_{key}_{i}',
                          'prompt_messages':[{'role':'user','content':f'{issue} Return the complete corrected component. Preserve all other behavior.\n```svelte\n{code.replace(good,bug)}\n```'}],
                          'chosen':answer(code),'rejected':answer(code.replace(good,bug))})
    return pairs

def answer_blocks(row):
    """Numeric-normalized code blocks across all assistant turns."""
    fence=chr(96)*3
    return {normalized(s.strip()) for m in row['messages'] if m['role']=='assistant'
            for s in re.findall(fence+r'(?:rust|rs|svelte|ts|typescript|glsl)\s*\n(.*?)'+fence,m.get('content') or '',re.S) if s.strip()}
