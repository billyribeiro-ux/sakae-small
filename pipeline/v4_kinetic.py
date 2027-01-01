"""Svelte motion studies with actual frames, code-level counterexamples and tested edits."""
from pathlib import Path
import json
import shutil
import sys
from v4_quality import ROOT, fingerprint
from v4_workshop_gate import WEB, run

HERE = ROOT/'pipeline/v4_motion_studies'
PROOF = ROOT/'reports/v4_kinetic.json'
GALLERY = ROOT/'reports/v4_browser'
STUDIES = {
    "Estuary": (
        "Create an art print for a Breton tide almanac. Connect the water, solar disc and tide reading to native vertical scroll. Ebb, Slack and Flood must also be keyboard destinations. Keep the print sticky over 260vh. Provide a short-window layout and discrete plates with reduced motion.",
        "A print dealer wants to explain the relationship between two pigments and time. How would you link illustration, reading order and scrolling? Include a way to test whether the idea works when visitors reverse course.",
        "Use two printing passes. Hold a vermilion field still and cut a pale sun out of it. Run a blue overprint of alternating thick and fine curves across the cutout. Set the italic masthead across the sheet edge so a reader sees the paper before reading the measurement. Make vertical travel a reversible observation of water level. Derive the curve phase, sun position, plate selection and reading from the same clamped scroll fraction. Check that returning to a quarter of the strip reproduces the same contours. With reduced motion, keep three discrete impressions and a direct route to each.",
        [
            ("reverse","The blue plate runs backward relative to the tide labels. At the final station the sun belongs on the left at x=227. Restore the forward interpolation.", "355-128*phase","227+128*phase"),
            ("snap","A reduced-motion user still sees intermediate wave positions. Quantize only the reduced path to the nearest half interval.", "reduce ? Math.round(2*t)/2 : t","reduce ? Math.floor(100*t)/100 : t")
        ]),
    "Luminaire": (
        "Build a quiet product page for the Petal table lamp. Model 38 amber folded leaves around a luminous core in Three.js. Articulate the fins with one keyboard-operable aperture slider in degrees. Preserve the silhouette without WebGL. Use on-demand damped movement, recover from context loss, and release this canvas's resources when removed.",
        "A lighting catalogue needs an ownable product interaction for a paper shade. Propose a physical mechanism, light direction and composition. How would you preserve it on a phone without a GPU?",
        "Treat each rib as a leaf that turns about a radial hinge. Let opening increase the radius as well as the angle so slivers of the luminous core appear through the shade. Keep the camera still. A cool, faint fill and warm grazing light distinguish the thin edges from the deep folds. Offset the pool of light opposite the large serif title on wide screens, then put the lamp between the title and a thumb-width control on mobile. A projected ellipse for each rib can convey opening without WebGL. Keep the same degree readout, endpoints and keyboard steps in both renderers.",
        [
            ("range","End only opens the lamp halfway. Restore the signed-off 90 degree endpoint without changing the input step.", 'min="0" max="90"', 'min="0" max="45"'),
            ("settle","After releasing the slider at 90°, the rendered shade stops partway and disagrees with the degree readout. Repair the convergence branch while keeping damping.", "if (Math.abs(angle-open) < .04) angle=open","if (Math.abs(angle-open) < .04) angle=open/2")
        ]),
    "Pressing": (
        "Invent a kinetic record shop with three physical twelve-inch editions. Draw evolving geometric sleeve prints and grooved vinyl. A choice must immediately change the artist, runtime and pressed state. Use a single interruptible GSAP playhead for the mechanics, let reduced motion settle instantly, and support repeated rapid keyboard selection.",
        "Give an independent label a visual identity for browsing three editions without playing audio. Describe a transition that communicates a change of edition even if interrupted mid-turn.",
        "Use a single print code for each edition. Pair acid yellow with ultramarine, coral with plum and ice blue with cinnabar. On selection, change the stock, artist and catalogue number together. Leave the disc at its current angle and turn from there. Slide its edge out as the ink rosette opens, then reseat it at the new stop. Share one floating position between these movements. Retarget from the visible position when someone skips ahead. Test first to last to middle before the first spin finishes and check that the accessible selection, label and disc all finish on the middle pressing.",
        [
            ("selection","The navigation highlights a different edition from the current pressing. Preserve keyboard focus and correct the computed pressed state.", "aria-pressed={selected===i}", "aria-pressed={selected===(i+1)%3}"),
            ("cut","On a motion preference change in mid-turn, the label updates but the record returns to the first sleeve. Synchronize both values with the current choice.", "pose=head.value=selected","pose=head.value=0")
        ])
}


def source(name):
    return (HERE/(name+'.svelte')).read_text().strip()


def variants():
    for name, (*_, faults) in STUDIES.items():
        body = source(name)
        yield name, body
        for key, _, good, bad in faults:
            if body.count(good)!=1 or bad in body:
                raise ValueError(name + ' anchor ' + key)
            yield name+'_'+key, body.replace(good,bad)


def render(d):
    d.mkdir(exist_ok=True,parents=True)
    if not (d/'node_modules').exists():
        (d/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
    shutil.copyfile(WEB/'package.json',d/'package.json')
    fields = []
    for key, body in variants():
        (d/(key+'.svelte')).write_text(body+'\n')
        fields.append(key)
    imports = ''.join(f"import {key} from './{key}.svelte'\n" for key in fields)
    (d/'entry.ts').write_text(imports+"""
import { mount, unmount } from 'svelte'
const components={"""+','.join(fields)+"""}
const id=location.hash.slice(1) as keyof typeof components
const instance=mount(components[id],{target:document.body})
Object.assign(window,{removeStudy:()=>unmount(instance)})
""")
    (d/'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Motion studies</title><style>body{margin:0}*{box-sizing:border-box}</style><body><script type="module" src="/entry.ts"></script></body></html>')
    (d/'vite.config.ts').write_text("""import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte({compilerOptions:{runes:true}})]})""")
    (d/'tsconfig.json').write_text(json.dumps(dict(contentMappers=[dict(package='@sveltejs/ts-content-mapper')],
        compilerOptions=dict(module='esnext',target='es2023',strict=True,moduleResolution='bundler',skipLibCheck=True,
            allowImportingTsExtensions=True,noEmit=True,verbatimModuleSyntax=True),include=['*.svelte','entry.ts'])))
    run(d,WEB/'node_modules/.bin/tsc','--noEmit','--runExternalCode')
    print(run(d,WEB/'node_modules/.bin/svelte-check','--tsconfig','./tsconfig.json','--fail-on-warnings')[-240:])
    print(run(d,WEB/'node_modules/.bin/vp','build')[-280:])
    shutil.copyfile(HERE/'verify.cjs',d/'verify.cjs')
    print(run(d,'node','verify.cjs',timeout=360)[-580:])
    return json.loads((d/'metrics.json').read_bytes())


def captures(name):
    return [f"{name}-390-first.png"]+[f"{name}-1280-{stage}.png" for stage in ("first","middle","last")]


def artwork():
    return {'workshop/'+image:GALLERY/('kinetic-'+image) for name in STUDIES for image in captures(name)}


def drivers():
    return {p.name:fingerprint(p) for p in [Path(__file__),HERE/'verify.cjs',WEB/'pnpm-lock.yaml',
            *(HERE/(name+'.svelte') for name in STUDIES)]}


def validate(doc):
    def check(ok,why):
        if not ok:raise ValueError('Motion evidence: '+why)
    check(doc['sources']==drivers(),'source mismatch')
    expected={(engine,name,width,'',name=='Luminaire' and engine!='chromium')
        for engine in ('chromium','webkit','firefox') for name in STUDIES
        for width in ([390,1280,320,768,1440] if engine=='chromium' else [390,1280])}
    expected.add(('chromium','Luminaire',390,'',True))
    expected.update(('chromium',name,768,k,False) for name,(*_,faults) in STUDIES.items() for k,*_ in faults)
    for r in doc['results']:
        key=tuple(r[k] for k in ('engine','name','width','fault','fallback'))
        check(key in expected and not r['errors'],'trial '+str(key))
        expected.remove(key)
        engine,name,width,fault,fallback=key
        if fault:
            check(fault in r['failed'],'mutation '+fault)
            continue
        check(not r['failed'] and len({r[k] for k in ('first','middle','last')})==3,'visual change')
        if not fallback:
            check(r['frames']>=(7 if name=='Estuary' else 3),'frames')
            if engine=='chromium':
                check(r['violations']==[],'accessibility')
                if name=='Luminaire':check(r['restored'] is True,'context restoration')
                for stage in ('first','middle','last'):
                    file=f'{name}-{width}-{stage}.png'
                    if file in captures(name):
                        check(fingerprint(GALLERY/('kinetic-'+file))==r[stage],'frame '+file)
    check(not expected,'missing trial')


def rows():
    validate(json.loads(PROOF.read_bytes()))
    examples=[]
    for name,(brief,question,concept,faults) in STUDIES.items():
        def add(label,user,answer,images=None):
            row=dict(id='kinetic_'+name+'_'+label,mode='instruct',pillar='motion_design',domain='svelte5',
                     messages=[dict(role='user',content=user),dict(role='assistant',content=answer)])
            if images:row['images']=images
            examples.append(row)
        body=source(name)
        add("concept",question,concept)
        paths=['workshop/'+file for file in captures(name)]
        request=brief+" Return a single Svelte 5 component with strict TypeScript. Match the mobile and desktop entry frames and the two later desktop states. Use border-box sizing, no page margin, visible focus and no external requests. Clean up on unmount."
        add("component",[dict(type='image',image=p) for p in paths]+[dict(type='text',text=request)],
            "```svelte\n"+body+"\n```",paths)
        for key,issue,good,bad in faults:
            broken=body.replace(good,bad)
            i=broken[:broken.index(bad)].count('\n')
            excerpt='\n'.join(broken.splitlines()[max(0,i-5):i+5])
            if excerpt.count(bad)!=1 or broken.replace(bad,good)!=body:
                raise ValueError('Bad motion patch '+key)
            add(key,issue+f" Patch {name}.svelte. Give just one JSON object with the exact search and replace strings.\n```svelte\n"+excerpt+"\n```",
                json.dumps(dict(search=bad,replace=good),ensure_ascii=False))
    return examples


if __name__=='__main__':
    work=Path(sys.argv[1]).resolve()
    result=render(work)
    report=dict(sources=drivers(),results=result)
    if sys.argv[2:]==['--record']:
        for name in STUDIES:
            for filename in captures(name):
                shutil.copyfile(work/filename,GALLERY/('kinetic-'+filename))
        validate(report)
        PROOF.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    else:
        validate(json.loads(PROOF.read_bytes()))
        print('Local browser reproduction passed',len(result),'trials')
