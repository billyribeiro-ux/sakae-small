"""Stage independent skill exercises only. No modification to training inputs or held-out scores."""
from decode import HERE, ROOT, Path, sys, json, sha, digest, require
import tempfile
import subprocess
import re
import judge
from report import verify_frames
from v4_similarity import question, targets, grams

SOURCE=HERE/'practice'
CANDIDATE=ROOT/'data/sakae_mini_v4_round3_candidate'
RUST={
'watch':('In a Tokio frame scheduler implement newer(rx: &mut watch::Receiver<u64>, seen: u64) as an async function. Return the newest frame ID if strictly newer, otherwise wait. Handle disconnection by returning None after any unseen last value.',
 'frame > seen','frame >= seen',
 '#[tokio::test] async fn witness(){let(tx,mut rx)=tokio::sync::watch::channel(3);drop(tx);assert_eq!(newer(&mut rx,3).await,None)}'),
'signals':('Create a thread-safe countdown for render dependencies. Accept an Arc<AtomicU32>, return a repeatable zero-argument closure. Exactly the transition from one to zero returns true. Never wrap or decrement below zero.',
 '== Ok(1)','== Ok(2)',
 '#[test]fn witness(){let a=std::sync::Arc::new(std::sync::atomic::AtomicU32::new(1));let f=countdown(a);assert!(f());assert!(!f());}'),
'quorum':('Three distinct worker IDs must acknowledge each job before publishing it. Write arrive(&DashMap<u64,BTreeSet<u32>>,job:u64,worker:u32) -> bool that signals only the third distinct arrival per job. Keep the set for later inspection and tolerate retries and parallel calls.',
 'arrivals.insert(worker) && arrivals.len() == 3','{arrivals.insert(worker);arrivals.len()==3}',
 '#[test]fn witness(){let m=dashmap::DashMap::new();let hits=std::thread::scope(|s|{let w:Vec<_>=(0..9).map(|n|s.spawn({let a=&m;move||arrive(a,6,n%3)})).collect();w.into_iter().map(|j|u32::from(j.join().unwrap())).sum::<u32>()});assert_eq!(hits,1)}'),
'packets':('A media bridge requires a reusable Rust closure for emitting packets. packet(header: Vec<u8>) should accept owned payloads through the returned Fn, yielding a boxed Send future. Each result contains the header, a two-byte unsigned big-endian payload length, then the payload. Return None for excessive payloads. Support multiple outstanding calls after the closure is dropped.',
 'to_be_bytes','to_le_bytes',
 '#[tokio::test]async fn witness(){let f=packet(vec![]);let bytes=f(vec![0;258]).await.unwrap();assert_eq!(&bytes[..2],&[1,2]);}'),
'cull':('Fix this compositing helper. Remove layers below the opacity floor, retain the rest in order, and report how many were removed.',
 'a >= min_alpha','a > min_alpha',
 '#[test]fn witness(){let mut a=vec![(1,0),(2,0)];assert_eq!(visible(&mut a,0),0);assert_eq!(a.len(),2)}'),
'commit':('Fix the incorrect error type in this Tokio transaction completion function. A vanished sender maps to the string writer gone. A writer rejection must keep its own error.',
 'String::from("writer gone"))?', 'String::from("writer gone"))',
 '#[tokio::test]async fn witness(){let(t,r)=tokio::sync::oneshot::channel();t.send(Ok(29)).unwrap();assert_eq!(commit(r).await,Ok(29));}'),
'xy':('Expose extent(points:&[i16])->Vec<i16> to JavaScript through wasm-bindgen. Scan signed interleaved x,y pairs and return min x, min y, max x and max y. Ignore a trailing single coordinate and return an empty vector if no pair exists.',
 'x1.max(p[0])','x1.min(p[0])',
 '#[test]fn witness(){assert_eq!(extent(&[-32768,32767,8,-12,9]),[-32768,-12,8,32767]);}')
}

def replace(source,a,b):
    require(source.count(a)==1,'not a single mutation '+a)
    return source.replace(a,b)


def block(tag,src):
    return '```'+tag+'\n'+src.strip()+'\n```'


def row(key,pillar,prompt,answer):
    return dict(id='studio_'+key,mode='instruct',pillar=pillar,topic=key,
                messages=[dict(role='user',content=prompt),dict(role='assistant',content=answer)])


def verify_pair(base,key,item,good,bad):
    require(good['passed'] is True and bad['passed'] is False,key+' '+good['reason']+' '+bad['reason'])
    rec=dict(id=key,item=item,hash=digest(item),positive=good,negative=bad)
    (base/'studio'/(key+'.json')).write_text(json.dumps(rec,indent=2)+'\n')
    print(key,good['reason'],bad['reason'][:50],flush=True)


def rust(base):
    worker=(HERE/'rust_worker.py').read_text().replace("{'premultiply':'tint','peaks':'peaks'}","{'xy':'extent'}")
    folder=base/'studio'
    (folder/'rust_worker.py').write_text(worker)
    judge.score.HERE=folder
    for key,(desc,a,b,test) in RUST.items():
        src=(SOURCE/(key+'.rs')).read_text()
        broken=replace(src,a,b)
        if key in ('cull','commit'):
            desc+='\n'+block('rust',broken.split('#[')[0])
        item=row(key,'wasm32' if key=='xy' else 'rust_2024',desc+'\nSupply one Rust 2024 library in a rust code block with regression tests.',block('rust',src))
        task=dict(id=key,track='wasm32' if key=='xy' else 'rust_repair')
        good,bad=(judge.score.sandbox(task,block('rust',code),test) for code in (src,broken))
        if not good['passed']:print(good.get('evidence','')[-520:])
        verify_pair(base,key,item,good,bad)


if __name__=='__main__' and sys.argv[2]=='native':
    base=Path(sys.argv[1])
    (base/'studio').mkdir(exist_ok=True)
    rust(base)

SERVICE={
'merge':('Fix this subtitle reconciler. The new array must contain a fresh object for every cue whose id occurs in offsets, including zero offsets. Other references must survive unchanged. Never mutate inputs.',
'''type Cue = { id: string, start: number }
export function translate(cues: Cue[], offsets: Map<string, number>): Cue[] {
  return cues.map(cue => {
    const delta = offsets.get(cue.id)
    if (delta === undefined) return cue
    return { ...cue, start: cue.start + delta }
  })
}''','delta === undefined','!delta',
'''const a=[{id:"x",start:4},{id:"y",start:1},{id:"x",start:11}];
const b=m.translate(a,new Map([["x",0],["y",-2]]));const c=m.translate(a,new Map());
return a!==b&&b[0]!==a[0]&&b[2]!==a[2]&&b[1].start===-1&&a[1].start===1&&a!==c&&a.every((x,i)=>c[i]===x)'''),
'blend':('Review the color mixer. For finite channels and interpolation fraction the output must be the straight linear interpolation between endpoints, rounded to the nearest integer. The fraction can be outside 0 to 1 for extrapolation. Use JavaScript rounding.',
'export const mix = (a:number, b:number, t:number) => Math.round(a + (b - a) * t)',
'a + (b - a) * t','(b - a) * t',
'return m.mix(29,42,.5)===36&&m.mix(51,44,2)===37&&m.mix(50,30,0)===50&&m.mix(13,3,-1)===23'),
'ease':('Review the animation clock. A timeline in seconds must hold at zero until its start, reach 1 at the end and stay there. Durations are positive, inputs finite.',
'''export function fraction(now: number, start: number, duration: number) {
  return Math.min(1, Math.max(0, (now - start) / duration))
}''','(now - start) / duration','now / duration',
'return [0,3,4,5,6,7,8].every((n,i)=>m.fraction(n,4,3)===[0,0,0,1/3,2/3,1,1][i])'),
'pixels':('Review the frame buffer sizing function in src/lib/buffer.ts. Both CSS dimensions are positive numbers. Allocate enough physical pixels on each axis at the specified positive pixel ratio and return total pixels.',
'''export function area(w: number, h: number, ratio: number) {
  return Math.ceil(w * ratio) * Math.ceil(h * ratio)
}''','Math.ceil(w * ratio) * Math.ceil(h * ratio)','Math.ceil(w * h * ratio * ratio)',
'return m.area(3,5,1.5)===40 && m.area(1,1,2)===4 && m.area(.1,6,1)===6'),
'phase':('A stop-motion player ping-pongs from the first to last frame then back without holding a turning point twice. The frames array has at least two entries. The tick is a nonnegative integer. Is this safe to ship? State the verdict and demonstrate it in a runnable TypeScript regression check.',
'''export function index(tick: number, size: number) {
  const end = size - 1
  return end - Math.abs(tick % (end * 2) - end)
}''','end * 2','end * 2 + 1',
'return [0,1,2,3,2,1,0,1].every((n,i)=>m.index(i,4)===n)&&[0,1,0,1].every((n,i)=>m.index(i,2)===n)')
}

def services(base):
    for k,(desc,good,a,b,test) in SERVICE.items():
        broken=replace(good,a,b)
        source=good if k in ('blend','phase') else broken
        prompt=desc+'\n'+block('ts',source)
        tag='ship_auditor'
        if k=='merge':
            prompt+='\nRespond with one corrected TypeScript module.'
            answer=block('ts',good)
            tag='ts_repair'
        if k in ('blend','ease'):
            prompt+='\nOnly return a JSON object with verdict PASS or FAIL and replacement (the complete revised module or null on PASS).'
            answer=json.dumps(dict(verdict='PASS' if source==good else 'FAIL',
                                   replacement=None if source==good else good),separators=(',',':'))
        if k=='blend':
            prompt=prompt.split('Only return')[0]+'Return a JSON object with verdict PASS or FAIL, replacement (null on PASS), and checks, an array of runnable TypeScript assertions for base color, half steps and extrapolation with mix in scope.'
            assertions=['if (mix(50,30,0)!==50) throw Error("base")',
                        'if (mix(29,42,.5)!==36) throw Error("half")',
                        'if (mix(13,3,-1)!==23 || mix(51,44,2)!==37) throw Error("range")']
            answer=json.dumps(dict(verdict='PASS',replacement=None,checks=assertions),separators=(',',':'))
            good+='\n'+'\n'.join(assertions)
            broken+='\n'+'\n'.join(assertions)
        if k=='pixels':
            prompt+='\nReturn JSON with verdict, escalation_reason, findings, patches and regression_test_patch. For a blocking defect specify file, exact search and replace text and a TypeScript assertion with area in scope. Use null when escalation is unnecessary.'
            path='src/lib/buffer.ts'
            doc=dict(verdict='FAIL',escalation_reason=None,findings=[dict(file=path,line=2,severity='blocker',
                title='Fractional device pixels clip the frame',evidence=b,
                impact='A 3 by 5 CSS pixel surface at 1.5 needs 5 by 8 physical pixels. Rounding the product gives 34 and leaves six pixels missing.')],
                patches=[dict(file=path,search=b,replace=a)],regression_test_patch='if (area(3, 5, 1.5) !== 40) throw Error("clipped raster")')
            answer=json.dumps(doc,separators=(',',':'))
            require(replace(source,doc['patches'][0]['search'],doc['patches'][0]['replace'])==good,k)
            good+='\n'+doc['regression_test_patch']
            broken+='\n'+doc['regression_test_patch']
        if k=='phase':
            assertion='''const expected = [0, 1, 2, 3, 2, 1, 0, 1]
for (const [tick, frame] of expected.entries()) {
  if (index(tick, 4) !== frame) throw Error("duplicate endpoint")
}'''
            answer='PASS. Each period is twice the number of gaps between frames. The distance from the turning tick rises and falls by one, so neither endpoint is held.\n'+block('ts',good+'\n'+assertion)
            good+='\n'+assertion
            broken+='\n'+assertion
        item=row(k,tag,prompt,answer)
        task=dict(id=k,track='ts_repair')
        positive,negative=(judge.grade(task,block('ts',s),dict(test=test),base/'studio') for s in (good,broken))
        require('runs' in positive and 'runs' in negative,k+' must run both variants')
        verify_pair(base,k,item,positive,negative)

if __name__=='__main__' and sys.argv[2]=='services':services(Path(sys.argv[1]))


ART={
 'aperture':('3d','Iris Works','Stop down','Small aperture','Build a bronze lens mount with a twelve-leaf iris that closes around the optical axis. Set a warm editorial tone. Use Three.js WebGL with real perspective and lights. Keep still between changes. Animate over 600 ms and support mid-motion reversals.','html','button.addEventListener(\'click\''),
 'spiral':('3d','Counterturn','Twist','Helix','Create a kinetic sculpture. Use instanced Three.js geometry for eighteen brass fins around a shared spindle. In 600 ms twist them progressively into a helix. Provide reversible controls, perspective, lighting, responsive camera framing and resource cleanup.','svelte','onclick='),
 'thread':('motion','Red Thread','Trace','Stitched','Make a screen printed sewing pattern with an SVG line that draws along a winding path. Animate with GSAP over 650 ms and reverse from the current position at any point.','html','button.onclick='),
 'chart':('motion','Blue Hour','Read depth','Depth in metres','Tell a bathymetry story over at least three viewport heights. Pin an SVG and continuously reveal a depth profile while scrolling in either direction. A separate button must reveal a depth legend.','html','button.onclick='),
 'studio':('layout','Type Shop','Sorts','Type specimen','Design a typographic specimen drawer in a letterpress shop. Reveal sample lettering and printing details in a named modal, manage focus, Escape and reopening.','svelte','onclick={openSheet}'),
 'tempo':('motion','Tempo Map','Expand','Expanded','Design a high contrast interactive sequencing board. A stale toggle prevented rapid direction changes. Unfold an SVG accordion of sequencer steps in 650 ms using the current position as the starting point. Respect reduced motion on first load and when changed at runtime.','svelte','onclick=')
}

def exercise_art(base,keys):
    for k in keys:
        track,title,button,status,brief,fmt,event=ART[k]
        deps=('Use one Svelte 5 TypeScript component in a svelte block.' if fmt=='svelte' else
              'Use one standalone HTML document in an html block. The host has a local three ES module and a global GSAP object.')
        prompt=f'{brief} Use an h1 reading "{title}" and the button name "{button}". Display "{status}" once activated. Make the scene visible on phones and desktops and support the keyboard and reduced motion. No remote requests. {deps}'
        src=(SOURCE/(k+'.'+fmt)).read_text()
        mutant=replace(src,event,event.replace('click','contextmenu'))
        item=row(k,track,prompt,block(fmt,src))
        cfg=dict(title=title,button=button,output=status,component=fmt=='svelte',
                 kind={'chart':'scroll','thread':'gsap'}.get(k,'toggle'))
        results=[]
        for status_ok,code in [(True,src),(False,mutant)]:
            dest=base/'studio'/str(status_ok)
            g=judge.grade(dict(id=k,track=track),block(fmt,code),cfg,dest)
            print(k,status_ok,g['passed'],g['reason'][:140],flush=True)
            require(g.get('runs'),k+' must render')
            for obs in g['runs']:verify_frames(obs['frames'],dest/'frames')
            results.append(g)
        verify_pair(base,k,item,*results)


if __name__=='__main__' and sys.argv[2]=='art':
    exercise_art(Path(sys.argv[1]),sys.argv[3:])


def inspect(base):
    rows=[]
    record={}
    for key in [*RUST,*SERVICE,*ART]:
        src=base/'studio'/(key+'.json')
        r=json.loads(src.read_bytes())
        item=r['item']
        require(key==r['id']==item['topic'] and r['hash']==digest(item),key)
        if key in RUST or key in ART:
            ext=ART[key][5] if key in ART else 'rs'
            source=(SOURCE/(key+'.'+ext)).read_text()
            require(block('rust' if ext=='rs' else ext,source)==item['messages'][-1]['content'],'source '+key)
        counts={}
        for part,truth in [('positive',True),('negative',False)]:
            result=r[part]
            require(result['passed'] is truth,'mutation '+key)
            frames=0
            runs=result.get('runs',[])
            if key in ART:
                require(len(runs)==(3 if ART[key][0]=='3d' else 9),key)
            for obs in runs:
                folder=base/'studio'
                if key in ART:folder/=str(truth)
                frames+=verify_frames(obs['frames'],folder/'frames')
            counts[part]=dict(reason=result['reason'],runs=len(runs),frames=frames)
        record[key]=dict(sha256=sha(src.read_bytes()),**counts)
        rows.append(item)
    return rows,record


def additional(rows):
    items=[grams(f(r)) for f in (question,targets) for r in rows]
    out={}
    def add(name,values):
        out[name]=max(len(a&b)/len(a|b) for a in items for b in [grams(v) for v in values] if a or b)
    for name in ('blind','stackprobe','round3'):
        add(name,[json.loads(line)['prompt'] for line in (HERE.parent/name/'briefs.jsonl').read_bytes().splitlines()])
    for name in ('blind/fixes','round3/repairs'):
        add(name,[p.read_text() for p in (ROOT/'reports'/name).iterdir() if p.is_file()])
    require(max(out.values())<.80,'held-out similarity '+str(out))
    return out


def build(base):
    from lessons import nearest
    from transformers import AutoProcessor
    from sft import encode_row
    rows,record=inspect(base)
    overlap=additional(rows)|nearest(rows)
    print(overlap,flush=True)
    proc=AutoProcessor.from_pretrained(str(base/'model'),local_files_only=True)
    tok=proc.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    eos=tok.convert_tokens_to_ids('<|im_end|>')
    for r in rows:
        batch=encode_row(r,proc,prefix,eos,24576,None)
        require(batch is not None,'unencodable '+r['topic'])
        labels=[n for n in batch['labels'][0].tolist() if n!=-100]
        require(labels and labels[-1]==eos and r['messages'][-1]['content'] in tok.decode(labels),r['topic'])
        record[r['topic']].update(supervised_tokens=len(labels),sequence_length=int(batch['labels'].shape[-1]))
    payload=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode()
    proof=dict(eligible_for_training=False,integrated=False,model_updated=False,
               checks=record,max_jaccard=overlap,builder=sha(Path(__file__).read_bytes()),
               tokenizer=json.loads((ROOT/'reports/v4_gpu_cache.json').read_bytes())[0]['snapshot'],
               sha256=sha(payload))
    CANDIDATE.mkdir(exist_ok=True)
    (CANDIDATE/'practice.jsonl').write_bytes(payload)
    (CANDIDATE/'verification.json').write_text(json.dumps(proof,indent=2)+'\n')
    print(len(rows),'verified, controls rejected, all responses supervised')


if __name__=='__main__' and sys.argv[2]=='stage':build(Path(sys.argv[1]))

