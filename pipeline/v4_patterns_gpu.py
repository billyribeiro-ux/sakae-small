"""Ordered world and view transforms tested on Chromium and WebKit GPU backends."""
import itertools, re, json, random, subprocess
from v4_patterns import require, WEB, digest, fence
from v4_patterns_fragments import pack
from v4_capabilities import TRANSFORMS,TIMELINES,WGSL
POINTS=[((i%11-5)/5,(i%5-2)/2,(i%7-3)/4,[-.4,.25,.5,.75,1.,1.3,.125,0.,.625][i%9]) for i in range(67)]

def fields():
    options=list(itertools.product(range(16),repeat=3))
    random.Random(827).shuffle(options)
    seen=set()
    for a,b,j in options:
        if a==b or b in (3,5,13) or a==9:continue
        first,xform,move=TRANSFORMS[a]
        second,proj,project=TRANSFORMS[b]
        name,expr,clock=TIMELINES[j]
        if j in (5,7) and (a<3 or b<3):continue
        trig='let c=cos(t);\n  let s=sin(t);\n  ' if min(a,b)<3 else ''
        second_code=re.sub(r'\bv\b','world',proj)
        body=trig+'let world = '+xform+';\n  let point = '+second_code+';'
        good=WGSL.replace('CLOCK',expr).replace('ROTATIONlet point = FORM;',body)
        bad=good.replace('let t = '+expr+';','let t = 1.-('+expr+');')
        wanted=[]
        for x,y,z,p in POINTS:
            t=clock(min(1,max(p,0)))
            xyz=project(*move(x,y,z,t),t)
            wanted.extend((*xyz,t))
        sig=digest([round(v,5) for v in wanted])
        if sig in seen:continue
        seen.add(sig)
        yield (a,b,j),good,bad,wanted,sig

def fill(order,gate,fresh,ledger):
    pool=fields()
    for r in order:
        for (a,b,j),good,bad,wanted,sig in pool:
            q=(f"Implement an ordered WebGPU deformation in WGSL. First {TRANSFORMS[a][0]}, then use that result to {TRANSFORMS[b][0]}. "
               f"Use {TIMELINES[j][0]} for t given x=clamp(w,0,1). Write vec4f(position,t). "
               'Group zero, source and outputData are storage arrays of vec4f at bindings 0 and 1. Source xyz lies in [-1,1]. Use deform, 64 threads, and check both lengths.')
            # Some briefs ask only for a deformation inside the already-bounds-checked host.
            for variant in ('module','body'):
                pre=good[:good.index('  let t =')]
                tail=good[good.index('  outputData[i]'):]
                sliced=variant=='body'
                def output(code):return code[len(pre):-len(tail)] if sliced else code
                msg=q if not sliced else q+' The dispatch is provided. Return only the missing statements for t and point.\n'+fence('wgsl',pre+'  // missing\n'+tail)
                row=pack(r,msg,fence('wgsl',output(good)),fence('wgsl',output(bad)),'webgpu_motion')
                if gate.accept(row):
                    fresh[r['id']]=row
                    ledger[r['id']]=dict(kind='gpu',operation=[a,b,j],variant=variant,vector=sig)
                    break
            if r['id'] in fresh:break
        require(r['id'] in fresh,'GPU pool exhausted')

def exercise(ledger):
    ops={tuple(meta['operation']):rid for rid,meta in ledger.items() if meta['kind']=='gpu'}
    tests=[]
    for k,g,b,w,sig in fields():
        if k in ops:
            rid=ops[k]
            require(sig==ledger[rid]['vector'],rid)
            tests.append(dict(id=rid,good=g,bad=b,expected=w))
            if len(tests)==len(ops):break
    require(len(tests)==len(ops)>0,'GPU coverage')
    out=json.loads(subprocess.check_output(['node','gpu.cjs'],input=json.dumps(dict(inputs=list(itertools.chain.from_iterable(POINTS)),examples=tests)),text=True,cwd=WEB,timeout=600))
    require(len(out)==2 and all(r['checked']==r['detected']==len(ops) for r in out),'GPU playback')
    return out
