"""Rebuild the active six-track RL exercises while retaining the original bank and grading contracts."""
import functools,json,subprocess
from collections import Counter
from copy import deepcopy
from pathlib import Path
from v4_diversity_gate import BANK,read,question
from v4_quality import fingerprint,ROOT
from v4_studio import CONTROLS,BUTTONS,LAYOUTS,studies
from v4_tracks import EXTRA
import v4_wasm_contracts as paired
from v4_patterns import near,require,fence,WEB,digest,load
from v4_patterns_art import build

NAME='rlvr_v4_prompts.jsonl'
REPORT=ROOT/'reports/v4_arch_bank.json'
# Each original study and each independent companion occurs exactly once.
# Balance the controller families across verdicts to avoid a label cue.
@functools.cache
def alternate(number):
    case=next(x for x in studies() if x['scene']==number-1 and x['curve']==14)
    k=case['kind']
    j=(k+2)%5
    desc,control,style=CONTROLS[j]
    old,markup,css=CONTROLS[k]
    motion=('smoothstep','x*x*(3-2*x)') if number%4 in (0,1) else ('half cosine','(1-Math.cos(Math.PI*x))/2')
    def revise(source):
        before=source.index('  const playhead')
        stop=source.index('  let t =',before)
        driver="""  let x=$state(.25)
  let handle=0
  onDestroy(()=>cancelAnimationFrame(handle))
  function seek(n:number) {
    cancelAnimationFrame(handle)
    position = Math.min(100,Math.max(0,n));
    const goal=position/100
    if(prefersReducedMotion.current){x=goal;return}
    const a=x, start=performance.now()
    function draw(time:number){
      const u=Math.min(1,Math.max(0,(time-start)/320))
      x=u===1?goal:a+(goal-a)*cubicOut(u)
      if(u<1)handle=requestAnimationFrame(draw)
    }
    handle=requestAnimationFrame(draw)
  }
"""
        src=(source[:before]+driver+source[stop:]).replace('import { Tween, prefersReducedMotion }',"import { onDestroy } from 'svelte'\n  import { prefersReducedMotion }")
        head=src[:src.index(css,src.index('<style>'))]
        src=head+style+('\n  '+BUTTONS if '<button' in control else '')+'\n  '+LAYOUTS[(number+2)%4]+'\n</style>'
        return src.replace(markup,control).replace(case['mapping'],motion[1]).replace('<span>Orbit</span>','<span>Cadence</span>')
    good=revise(case['good'])
    if case['fault']==2:
        bad=good.replace('if(prefersReducedMotion.current)','if(!prefersReducedMotion.current)')
    elif case['fault']==0:
        bad=good.replace('seek(n:number) {','seek(n:number) { n=25;')
    elif case['fault']==1:
        bad=good.replace('goal=position/100','goal=position/200')
    else:bad=revise(case['bad'])
    require(sum(x!=y for x,y in zip(good.splitlines(),bad.splitlines(),strict=True))==1,'unexpected mutation')
    prompt=case['prompt'].replace(old,desc).replace('one sine cycle from center',motion[0]).replace(case['mapping'],motion[1])
    return dict(case,kind=j,good=good,bad=bad,prompt=prompt,mapping=motion[1])

def use_companion(row):
    n=int(row['id'].split('_')[-1])
    return (n%2==0)==(row['expected_verdict']=='PASS')

def study(task):
    import v4_ship_reward as rewards
    n=int(task['id'].split('_')[-1])
    return alternate(n) if use_companion(task) else rewards.references()[n]

def review(r):
    case=study(r)
    code=case['good' if r['expected_verdict']=='PASS' else 'bad']
    r['prompt']='Audit `src/lib/Print.svelte` against the following acceptance criteria. '+case['prompt']+'\n'+fence('',code)
    r['messages'][-1]['content']=r['prompt']
    r['edition']='paired-interaction'
    return r

def render(directory):
    items=[]
    for n in range(1,17):
        c=alternate(n)
        steps=[50,75,100] if c['kind']==3 else [63,0,100]
        import math
        def response(x):
            return x*x*(3-2*x) if '3-2' in c['mapping'] else (1-math.cos(math.pi*x))/2
        items.append((c['good'],c['bad'],dict(title=str(n),study=[n,'Cadence'],control=c['kind'],
                      steps=steps,expected=[math.floor(response(x/100)*100+.5) for x in steps],fault=c['fault'])))
    directory.mkdir(exist_ok=False)
    build(items,directory)
    subprocess.run(['node',WEB/'audit-cycles.cjs',directory.resolve()],check=True)
    return load(directory/'rollouts.json')


CASES={
'axum_sem':[
 'An upload can fail after the first await. Send a second upload while the first is blocked, then retry after the failure.',
 'An empty batch currently occupies the last slot. Prove that a valid publish can still run in the same test.',
 'Test an exact-size upload and its oversized neighbor. Assert the rejected request never enters the handler.',
 'Race two posts with the same event ID and assert exactly one channel counter advances.',
 'Choose a deterministic delay in seconds. The successful response must omit the backoff hint.',
 'Start two publishers at a barrier. Assert the final counter is two and another channel remains untouched.',
 'Use injected membership state and test a forbidden channel alongside one the caller owns.',
 'After admission, enqueue work into a bounded channel. Return a retryable response on timeout and a different code if the consumer exited.'],
'jwt12':[
 'Build two verifier configurations sharing a key but representing different applications.',
 'Model two tenant issuers. Exercise the allowed tenant, a different tenant and an absent claim.',
 'Pass the clock into the minting helper. Avoid sleeps in the expiration test.',
 'Treat whitespace-only account IDs as invalid. Preserve nonempty Unicode identifiers.',
 'Cover a token that is currently active and one whose validity begins tomorrow.',
 'Keep failure categories internal. Verify malformed input and expiration have the same public error payload.',
 'Accept both current and retiring key identifiers during rotation. Do not perform I/O during lookup.',
 'Separate authentication from write authorization. The denied caller should still be allowed to view.'],
'argon2_garde':[
 'Test surrounding whitespace on both fields. A password with trailing space must stay distinct.',
 'Check the byte limit for multibyte input. Use a test counter to show that no worker started.',
 'Keep the permit in the blocking closure. Test both saturation and recovery after the worker returns.',
 'Keep salts independent across registrations and assert both resulting hashes verify against their original credential.',
 'Propagate join errors separately from invalid fields. Tests should discriminate variants without matching error strings.',
 'A two-character minimum must accept two accented letters and reject one regardless of UTF-8 width.',
 'Split the stored user record from its response type. Check the serialized DTO and diagnostic text for disclosure.',
 'Supply a corrupt persisted record and a well-formed record to the verification path. Distinguish corruption from a simple mismatch.'],
'tokio_tsrs':[
 'With one slot already filled, retry a rejected event after draining the queue. Preserve its original ID.',
 'Drop the consumer before dispatch. The caller needs a terminal result and ownership of the pending payload.',
 'Give each accepted event a sequence number. Inspect the receiver directly without using sleeps.',
 'Emit a binding that allows the UI to narrow a notification before reading its edited fields.',
 'Track the most recent accepted revision per resource. A failed enqueue must remain retryable.',
 'Show the separate capacity limits in a test with independent receivers. Do not silently drop either message.',
 'Encode the root and a linked child in one test. The exported client type should expose the optional link.',
 'Model shutdown with all senders released. Join the consumer and assert the final event count.'],
'sk37_vite_cfg':[
 'Point $ui at src/lib/ui relative to the config module, including when the process starts in another directory.',
 'Forward /health to the loopback development service on port 8080. Leave unrelated paths on the app server.',
 'Keep postgres out of the optimized client dependency set without disabling optimization for Svelte.',
 'Create maps without shipping a sourceMappingURL in the generated JavaScript. Keep developer builds unchanged.',
 'Use port 4317 for development and 4318 for review builds. Fail promptly on a collision.',
 'Document the minimum browser floor in a short comment and include Safari 17 and Chrome 120.',
 'Make the linked catalog and host resolve a single instance of three to avoid mismatched object identities.',
 'Place test artifacts under dist/fixture only in test mode, leaving the default production path intact.'],
'dot_prod':[
 'Distinguish a length error from the valid dot product of two empty vectors.',
 'Handle either input ending first without allocating padded copies.',
 'The scalar should retain the small residual after two large opposite projections cancel.',
 'A missing vector component should affect only its own product. Keep neighboring finite terms.',
 'The empty mesh must take an explicit zero result path, including when only the second argument is empty.',
 'Test a buffer one element longer than the unrolled block size. Do not lose the final coordinate.',
 'Compute the extra similarity score using the same projection routine, with no division on a zero-length normal.',
 'Use the projection code for the extra magnitude helper so the two exports stay consistent.'],
'lerp_buf':[
 'A late frame must stop at the target. A negative time fraction should leave the previous pose unchanged.',
 'Leave individual missing coordinates at their previous values, including in the middle of a valid pose.',
 'Treat a mismatched pose update as atomic. Check that the valid leading coordinate was never written.',
 'Use the extra entry point to advance an animation from a paused state. Document the step size.',
 'A short keyframe should animate the matching prefix while preserving the remaining camera coordinates.',
 'A failed clock read must produce a zero update count even when targets differ.',
 'End exactly on a fractional destination after starting far away. Include a cancellation-sensitive test.',
 'Both methods should agree at the endpoints but have distinct velocity profiles between them.'],
'clamp_rms':[
 'Apply the symmetric unit limiter to each sample independently. This meter measures the limited signal.',
 'Missing audio samples must not lower the reported level. Handle the case where no valid samples survive.',
 'Large finite audio values can overflow a single-precision square even when the final meter value is representable.',
 'The stream is invalid if even one value is infinite. A valid prefix must not contribute a partial measurement.',
 'Report absolute peak separately from energy. A negative impulse must affect both readings.',
 'Leave the raw meter unchanged. The additional meter should reject a constant DC offset.',
 'Document how the final unpaired sample is handled in the new channel meter. Preserve the mono API.',
 'Process a short final audio block in the same units as full blocks. Weight samples equally regardless of chunk size.'],
'moving_avg':[
 'A three-sample smoothing window on four points should produce two values with no startup padding.',
 'Keep one output per input. Divide early averages by the number actually available.',
 'Start the trend at the first observation. Extend it backwards when the full history is unavailable.',
 'An oversized window has no complete measurements. Avoid unsigned subtraction until after checking the range.',
 'Handle gaps without spreading NaNs into subsequent windows. Resume with the first valid measurement.',
 'Both ends of a short timeline need partial windows, with no artificial zeros.',
 'A disabled smoother should copy the source unchanged, including the final sample.',
 'Keep the ordinary smoother separate. The loop-aware helper must include samples across the seam.']
}

READS=[
'Check whether this animation spec requires an instantaneous transition under reduced motion.',
'List device widths and motion settings that QA has to exercise before a release.',
'Identify the first failing route and the observed response status in this incident report.',
'Find the deploy order and any mandatory verification before a migration can continue.',
'Summarize the design reviewer’s concerns about contrast, spacing and hierarchy with evidence.',
'Extract the component transitions, including how an empty state recovers after a failed load.',
'Compare the entry chunk sizes with the stated bundle budget and flag any excess.',
'Determine what would trigger a rollback and which verification must succeed afterward.']
CONFIG=[
'Use a fixed preview port and fail if it is occupied.',
'Emit hidden source maps in production for stack trace resolution.',
'Forward the local /health probe to the upstream service on port 8080.',
'Resolve one shared copy of svelte between the workspace and its component package.',
'Target ES2023 explicitly in the client build.',
'Place the production bundle under dist/preview instead of the default directory.',
'Collect fingerprinted assets under static/generated.',
'Bind the development listener only to 127.0.0.1.']

def revise(bank):
    result=deepcopy(bank)
    counts=Counter()
    for r in result:
        track=r['track']
        if track=='ship_auditor':
            review(r)
        elif track=='agentic_grounding':
            n=int(r['id'].split('_')[-1])-1
            k,op=divmod(n,4)
            if op in (0,2):
                path=r['expect']['arg_must_contain'][0]
                if op==0:q=READS[k]+' The attachment is stored at '+path+'. Use read_file before answering because its text is omitted.'
                else:q=CONFIG[k]+' Write '+path+' now with defineConfig from vite-plus, sveltekit from @sveltejs/kit/vite and adapter from @sveltejs/adapter-node. Pass adapter() to sveltekit. The edit is approved.'
                r['messages'][0]['content']=q
        elif r['subtrack'] in CASES:
            sub=r['subtrack']
            i=counts[sub]
            require(r['prompt'].endswith(EXTRA[sub][i]),r['id'])
            spec=r['prompt'][:-len(EXTRA[sub][i])].strip()
            intro=CASES[sub][i]
            if track=='wasm32' and sub=='lerp_buf':
                spec+=' Return the number of changed entries.'
            if track=='wasm32' and paired.number(r) in paired.APIS:
                spec+=' '+paired.description(r)
            r['prompt']=intro+'\n'+spec+' '+EXTRA[sub][i]
            counts[sub]+=1
    require(counts==Counter({k:8 for k in CASES}),'incomplete scenario coverage')
    return result

def compare(bank):
    hits=list(near([question(r) for r in bank]))
    return dict(pairs=len(hits),rows=len({k for i,j,_ in hits for k in [i,j]}),
                tracks=dict(Counter(bank[i]['track'] for i,j,_ in hits)))


def material():
    return ''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in revise(read(BANK))).encode()

def report(runs):
    source=read(BANK)
    active=revise(source)
    before,after=compare(source),compare(active)
    require(before['pairs']==128 and not after['pairs'],'RL near copies')
    for k in ('good','moving','bad'):
        require([x['i'] for x in runs[k]]==list(range(16)),'review coverage')
    require(not runs['errors'] and all(r['match'] and r['changed'] and not r['overflow'] for r in runs['good']+runs['moving'])
          and all(r['animated'] for r in runs['moving'])
          and all(r['overflow'] if r['fault']==4 else not r['changed'] if r['fault']==0 else not r['match']
                  for r in runs['bad']),'RL review replay')
    return dict(before=before,after=after,source=fingerprint(BANK),active=digest(material()),
                changed=[a['id'] for a,b in zip(active,source,strict=True) if question(a)!=question(b)],
                companion_sources=[digest(alternate(i)) for i in range(1,17)],browser=runs)

def verified():
    cert=load(REPORT)
    require(cert==report(cert['browser']),'RL evidence mismatch')
    return material()

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('directory',type=Path)
    ap.add_argument('--record',action='store_true')
    args=ap.parse_args()
    cert=report(render(args.directory))
    if args.record:REPORT.write_text(json.dumps(cert,indent=2,sort_keys=True)+'\n')
    else:require(load(REPORT)==cert,'RL browser evidence changed')
    print(cert['before'],cert['after'],len(cert['changed']),'revised questions')

