"""Executable implementation diversity, independent of prompt diversity."""
import collections, hashlib, itertools, json, re, sys
from pathlib import Path
from v4_quality import ROOT, fingerprint
from v4_diversity import PASS, AUD, answer, user, supervised, fence
from v4_similarity import targets, near, grams, key, question
from v4_variety import text_only
from v4_workshop_gate import WEB, run
from v4_diversity_gate import read
from grade_ship_auditor import validate_auditor_response

CERT=ROOT/'reports/v4_patterns.json'
F='```'
def require(x,msg):
    if not x:raise ValueError(msg)
def load(p):return json.loads(p.read_bytes())
def digest(x):return hashlib.sha256(x if isinstance(x,bytes) else json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def clean(s):
    try:return json.loads(s)==PASS
    except (TypeError,ValueError):return False

def payload(s):
    """Ignore the protocol, paths, tool IDs, unchanged search strings and review narration."""
    if s.startswith('{'):
        try:o=json.loads(s)
        except ValueError:o={}
        if 'verdict' in o:
            return '\n'.join(str(p.get('replace','')) for p in o.get('patches',[]) if isinstance(p,dict))+'\n'+str(o.get('regression_test_patch') or '')
        if o and all(isinstance(v,str) for v in o.values()):return '\n'.join(o.values())
    fragments=[]
    for line in s.splitlines():
        if not line.startswith('{"arguments":'):continue
        try:f=json.loads(line)
        except ValueError:continue
        p=f.get('arguments',{})
        if isinstance(p,str):
            try:p=json.loads(p)
            except ValueError:continue
        for field in ('content','new_string','replace','patch','code'):
            if isinstance(p.get(field),str):fragments.append(p[field])
    if fragments:return '\n'.join(fragments)
    xml=re.findall(r'<parameter=(?:new_string|content)>\n(.*?)\n</parameter>',s,re.S)
    if xml:return '\n'.join(xml)
    blocks=re.findall(r'```[^\n]*\n(.*?)\n```',s,re.S)
    return '\n'.join(blocks) if blocks else s

def shape(text):
    """Conservative exact syntax skeleton, deliberately lossy even about APIs."""
    p=payload(text)
    p=re.sub(r'//[^\n]*|/\*.*?\*/','',p,flags=re.S)
    p=re.sub(r'"(?:\\.|[^"\\])*"|' + "'(?:\\\\.|[^'\\\\])*'",'S',p)
    tokens=re.findall(r'\w+|[^\w\s]',p)
    if len(tokens)<12 or sum(not t.isalnum() for t in tokens)<5:return ''
    return ' '.join('v' if re.match(r'\w',t) else t for t in tokens)

def index(rows,negative=False):
    texts=[(r['rejected'].split('</think>')[-1].strip() if negative else targets(r)) for r in rows]
    mandated={i for i,t in enumerate(texts) if clean(t)}
    ids=[i for i in range(len(rows)) if i not in mandated]
    pairs={(ids[i],ids[j]) for i,j,s in near([texts[i] for i in ids])}
    shapes=collections.defaultdict(list)
    for i in ids:
        sig=shape(texts[i])
        if sig:shapes[sig].append(i)
    twins={(i,j) for v in shapes.values() for j,i in itertools.combinations(v,2)}
    def count(a):return len(set(itertools.chain.from_iterable(a)))
    return dict(total=len(rows),canonical=len(mandated),near_rows=count(pairs),near_pairs=len(pairs),shape_rows=count(twins),
                shape_pairs=len(twins),forms=len({key(texts[i]) for i in ids}),shapes=len(shapes)),pairs,twins

def graph(rows):
    summary,edges,shapes=index(rows)
    start=next(i for i,r in enumerate(rows) if 'chosen' in r)
    neg,bad,neg_shapes=index(rows[start:],True)
    pairs=edges|shapes|{(i+start,j+start) for i,j in bad|neg_shapes}
    report=dict(desired=summary,rejected=neg,union=len(pairs),
                within_sft=sum(i<start for i,j in edges),
                within_dpo=sum(j>=start for i,j in edges),
                cross_stage=sum(i>=start>j for i,j in edges))
    return report,pairs

def decoded(rows):
    """Check every nonempty extraction, including changes too short for a meaningful syntax shape."""
    def scan(group,negative):
        values=[r['rejected'].split('</think>')[-1].strip() if negative else targets(r) for r in group]
        body=[payload(t) for t in values if not clean(t)]
        body=[t for t in body if t.strip()]
        peers=list(near(body))
        return dict(rows=len(body),pairs=len(peers),affected=len({i for a,b,_ in peers for i in (a,b)}))
    return dict(desired=scan(rows,False),rejected=scan([r for r in rows if 'chosen' in r],True))

def plan(rows):
    report,pairs=graph(rows)
    by=collections.defaultdict(set)
    for i,j in pairs:by[i].add(j);by[j].add(i)
    keep=set()
    def priority(i):
        r=rows[i]
        return (not r['id'].startswith(('ready_','v4_replay_','v4_ui_','v4_motion_','v4_sk37_','v4_sv563_','v4_gpu_drizzle_')),
                clean(targets(r)) is False, not r.get('images'), len(by[i]),-len(targets(r)),i)
    for i in sorted(by,key=priority):
        if not by[i]&keep:keep.add(i)
    return report,[r for i,r in enumerate(rows) if i in by and i not in keep]

def baseline():
    from v4_ready import parent_corpus
    _,b,_=parent_corpus()
    return [json.loads(line) for f in ('sft_train.jsonl','dpo_v4_train.jsonl') for line in b[f].splitlines()]

def start(directory):
    rows=baseline()
    report,changed=plan(rows)
    print(json.dumps(report),flush=True)
    ids=[r['id'] for r in changed]
    (directory/'selection.json').write_text(json.dumps(dict(summary=report,ids=ids)))
    print('selected',len(ids),collections.Counter(tag(r) for r in changed).most_common(),flush=True)

def tag(r):
    t=r['id']
    if t.startswith('ready_'):return 'workshop'
    if t.startswith('dpo_'):return '_'.join(t.split('_')[:2])
    if t.startswith('refit_'):return 'refit_'+r['pillar']
    if t.startswith('v4_'):return '_'.join(t.split('_')[:2])
    if r.get('tools'):return 'tool'
    if targets(r).strip().startswith('{') and '"verdict"' in targets(r):return 'audit'
    return r.get('pillar') or r.get('domain') or 'other'

# Exact streaming Jaccard test with a fixed total ordering for every gram.
class Tracker:
    def __init__(self):
        self.lex={}
        self.bodies=[]
        self.post=collections.defaultdict(list)
        self.shapes=set()
    def signature(self,t,syntax=True):
        s=shape(t) if syntax else ""
        if s and s in self.shapes:return None
        if syntax and clean(t):return ('',set(),[])
        group={self.lex.setdefault(g,len(self.lex)) for g in grams(t)}
        # Randomization only permutes the ordering. Prefix completeness holds for any total order.
        prefix=sorted(group,key=lambda v:(v*2654435761)%4294967296)[:len(group)//5+1]
        for i in {i for g in prefix for i in self.post.get(g,[])}:
            b=self.bodies[i]
            if 5*min(len(group),len(b))>=4*max(len(group),len(b)) and 9*len(group&b)>=4*(len(group)+len(b)):
                return None
        return (s,group,prefix)
    def add(self,sig):
        s,group,prefix=sig
        for g in prefix:self.post[g].append(len(self.bodies))
        self.bodies.append(group)
        if s:self.shapes.add(s)

class Gate:
    def __init__(self):
        self.yes=Tracker()
        self.no=Tracker()
        self.prompts=set()
    def accept(self,r,initial=False):
        q=key(question(r))
        if not initial and q in self.prompts:return False
        plus=self.yes.signature(targets(r))
        if plus is None:return False
        if 'chosen' in r:
            minus=self.no.signature(r['rejected'].split('</think>')[-1].strip())
            if minus is None:return False
            self.no.add(minus)
        self.yes.add(plus)
        self.prompts.add(q)
        return True

FRAGMENTS='dpo_print v4_print refit_spatial_ui dpo_mined v4_replay dpo_travel v4_travel refit_svelte5_core dpo_gpu v4_gpu v4_http dpo_http v4_rust dpo_service refit_rust_service_metrics refit_rust_path_geometry v4_wasm refit_wasm32_canon v4_shader refit_glsl_motion dpo_transaction refit_drizzle_write v4_transaction refit_kit_drizzle v4_kit'.split()

def focus(rows,sel):
    from v4_patterns_fragments import fragments
    source={r['new_id']:k for k,r in load(ROOT/'reports/v4_variety.json')['lineage'].items()}
    gate=Gate()
    fresh={}
    ledger={}
    for r in rows:
        if r['id'] not in sel:require(gate.accept(r,True),'Locked row conflict '+r['id'])
    order=sorted([r for r in rows if r['id'] in sel and tag(r) in FRAGMENTS],
                 key=lambda r:(not r.get('images'),tag(r)!='v4_replay',tag(r)!='dpo_mined'))
    for r in order:
        rid=r['id']
        for new,record in fragments(r,source.get(rid)):
            if gate.accept(new):
                fresh[rid]=new
                ledger[rid]=record
                break
    return gate,fresh,ledger


VISUAL={
 '0012': ('Which part of the palette would you change first? Give a measurable acceptance condition.',
          'The text is almost the same dark blue as its surface. The reported 1.12:1 is inadequate even for large type. Keep the background, move the body ink to a light neutral such as #e8edf5 and require at least 4.5:1 against the rendered surface for ordinary copy. Sample the least favorable point of any gradient.'),
 '0013': ('Specify a typography regression test for the monograph, including how to avoid a false pass.',
          'Measure ink after the entry animation settles and fonts load. Resolve inherited color, opacity and the actual layer behind the paragraph. A nominally white token can still fail after compositing. Fail ordinary copy below 4.5:1. The recorded 1.12:1 should trip the test before changing the dark-on-dark text token.'),
 '0014': ('How would you isolate a theme-specific legibility regression without changing the composition?',
          'Inspect the atlas text and its surface in both themes. The reported foreground rgb(36, 43, 56) sits too close to rgb(28, 34, 45). Trace which inherited rule or local override supplies the ink. Correct the dark surface’s foreground token and check normal, hover and keyboard focus states. Zero measured overlap offers no evidence that changing grid tracks will help.'),
 '0022': ('Can we ship by clipping horizontal scroll at the page root? Identify what to investigate first.',
          'Clipping hides content. The heading alone reports 1,787 px of overflow. Give its grid track a zero minimum, allow the item to shrink and wrap long words, then measure again at a narrow width and with text enlarged. The page reports 2,758 px of excess width, so check the other descendants separately before closing the issue.'),
 '0025': ('Design a viewport test that distinguishes an oversized display title from layout instability.',
          'Wait for document.fonts.ready and compare the heading’s scrollWidth to its clientWidth at each breakpoint. Log the rightmost overflowing descendant too. Here the title exceeds its box by 1,914 px and the document by 2,885 px despite zero CLS. Bound the fluid type scale and remove any forced single line. Verify the whole title remains visible without a horizontal pan.'),
 '0049': ('Can this still and trace establish that reduced motion works? Describe a Svelte regression test.',
          'A still cannot establish motion behavior. One active frame loop might even be unrelated. Load once with reduced motion enabled, confirm the final hierarchy is readable immediately and observe transforms across several frames. Then switch the preference during playback. Cancel decorative animation, settle to the final state and remove the media listener on unmount. Navigate away and back to check for duplicate loops.'),
 '369': ('Review the attached desktop and phone deployment screens. Prioritize one navigation risk and one check for handling secrets.',
         'At phone width the quotas destination appears cut off at the end of the navigation row. Keep that route reachable through a labeled overflow menu or a scrollable tab strip that brings keyboard focus into view. In the desktop vault, verify the webhook key stays masked through navigation and refresh. Check the accessible name of Reveal once using a dummy credential and keep real secret values out of captures.')
}

def visual(r):
    from v4_patterns_fragments import pack
    short=r['id'].split('_')[-1]
    q,a=VISUAL[short]
    if short!='369':
        pre=text_only(r).split(chr(96)+'.\n')[0]
        pre=pre[:pre.index('telemetry: ')]+ 'telemetry: '+pre.split('telemetry: ')[1].split(chr(96))[1]
        q=pre+'\n'+q
    return pack(r,q,a,pillar='visual_review')

FILES=('sft_train.jsonl','dpo_v4_train.jsonl')
def assemble(blobs,recipes,collect=None):
    from v4_patterns_fragments import fragments
    import v4_patterns_tasks as k, v4_patterns_gpu as gpu, v4_patterns_database as db
    import v4_patterns_art as art, v4_patterns_native as native
    source={r['new_id']:key for key,r in load(ROOT/'reports/v4_variety.json')['lineage'].items()}
    rows=[json.loads(line) for f in FILES for line in blobs[f].splitlines()]
    pool={c['name']:c for family in ('service','spatial','layout') for c in k.cases(family)}
    fresh={}
    actual={}
    jobs=[]
    rest=[]
    for r in rows:
        rid=r['id']
        if rid not in recipes:continue
        rec=recipes[rid]
        kind=rec['kind']
        if kind in ('fragment','mined','context'):
            fresh[rid],actual[rid]=next((new,m) for new,m in fragments(r,source.get(rid)) if m==rec)
        elif kind in ('service','layout','spatial'):
            c=pool[rec['name']]
            fresh[rid],actual[rid]=k.module(r,c,rec['witness'],rec['variant'],rec['mode'])
            jobs.append((c,rec))
        elif kind=='visual':
            fresh[rid]=visual(r)
            actual[rid]=dict(kind='visual')
        else:rest.append(r)
    def group(*kinds):return [r for r in rest if recipes[r['id']]['kind'] in kinds]
    gate=seeded(rows,recipes,fresh,actual)
    gpu.fill(group('gpu'),gate,fresh,actual)
    queries=db.fill(group('write','rollup'),gate,fresh,actual)
    rust=native.fill(group('axum','wasm'),gate,fresh,actual)
    scenes=art.fill(group('gallery'),Gate(),fresh,actual)
    require(recipes==actual and fresh.keys()==actual.keys(),'recipe drift '+str([k for k,v in recipes.items() if actual.get(k)!=v][:6]))
    if collect is not None:collect.update(ts=jobs,db=queries,rust=rust,scenes=scenes)
    from v4_patterns_briefs import improve
    improve(rows,fresh,recipes,pool)
    result=dict(blobs)
    for f in FILES:
        def replace(line):
            r=json.loads(line)
            rid=r['id']
            if rid not in fresh:return line
            changed=fresh[rid]
            require(r.get('images')==changed.get('images') and ('chosen' in r)==('chosen' in changed),rid)
            require(targets(r)!=targets(changed) or 'chosen' in r and r['rejected']!=changed['rejected'],rid+' unchanged')
            changed['id']='pattern_'+digest(rid)[:20]
            return (json.dumps(changed,separators=(',',':'),ensure_ascii=False)+'\n').encode()
        result[f]=b''.join(replace(line) for line in blobs[f].splitlines(keepends=True))
    return result


def records(d):
    recipes={}
    for name in ['ledger1','gledger','db-records','native-records','art-records']:
        sub=load(d/(name+'.json'))
        require(not recipes.keys()&sub.keys(),name)
        recipes.update(sub)
    previous=load(d/'selection.json')
    for rid in sorted(set(previous['ids'])-recipes.keys()):recipes[rid]=dict(kind='visual')
    require(len(recipes)==3373 and set(recipes)==set(previous['ids']),'incomplete')
    recipes.update(load(d/'corrections.json'))
    return recipes
def hashes(blobs):return {k:digest(v) for k,v in blobs.items()}
def read_rows(blobs):return [json.loads(x) for k in FILES for x in blobs[k].splitlines()]
def record(d):
    from v4_ready import parent_corpus
    _,blobs,_=parent_corpus()
    rec=records(d)
    out=assemble(blobs,rec)
    for k in FILES:(d/('new-'+k)).write_bytes(out[k])
    rows=read_rows(out)
    print('assembled',len(rows),flush=True)
    report,pairs=graph(rows)
    print(report,flush=True)
    prior=read_rows(blobs)
    if pairs:print([(prior[i]['id'],prior[j]['id']) for i,j in sorted(pairs)[:12]],flush=True)
    require(not pairs,'conflicting implementations')
    evidence={k:load(d/(k+'-results.json')) for k in ('native','gpu','ts','db')}
    evidence['gallery']=load(d/'gallery/field.json')
    cert=dict(schema=1,decoded=dict(before=load(d/'decoded-parent.json'),after=decoded(rows)),recipes=rec,parent=hashes(blobs),material=hashes(out),before=load(d/'selection.json')['summary'],
              after=report,checks=evidence,changed={f:sum(json.loads(line)['id'] in rec for line in blobs[f].splitlines()) for f in FILES})
    validate(cert)
    CERT.write_text(json.dumps(cert,sort_keys=True,indent=2,ensure_ascii=False)+'\n')




def seeded(rows,sel,fresh,ledger):
    gate=Gate()
    for r in rows:
        rid=r['id']
        if rid in sel:
            if ledger.get(rid,{}).get('kind')!='fragment':continue
            r=fresh[rid]
        elif not targets(r).startswith(('```rust','```ts','```wgsl','```svelte')):continue
        require(gate.accept(r,True),rid)
    return gate



def validate(cert):
    require(cert['schema']==1 and len(cert['recipes'])==3416 and cert['changed']==dict(zip(FILES,(1898,1518))),'wrong cohort')
    require(cert['before']['union']==31885 and cert['after']['union']==0,'coverage')
    for group,total,exception in [('desired',7024,649),('rejected',1881,484)]:
        s=cert['after'][group]
        require(s['forms']==total-exception and s['total']==total and s['canonical']==exception and
                not any(s[k] for k in ('near_rows','near_pairs','shape_rows','shape_pairs')),group)
    require(all(v['pairs']==v['affected']==0 for v in cert['decoded']['after'].values()),'decoded code peers')
    checks=cert['checks']
    require(checks['ts']==dict(service=619,layout=236,spatial=585,caught=1440,probes=12724),'TS probes')
    for label,n,count in [('axum',104,1456),('wasm',43,215)]:
        require(checks['native'][label]==dict(checked=n,caught=n,probes=count),label)
    require(checks['db']==dict(queries=74,writes=dict.fromkeys('checked controls rollbacks races tenant stale denied'.split(),27)),'Postgres')
    g=checks['gpu']
    require([z['browser'] for z in g]==['chromium','webkit'] and all(z['samples']==67 and z['checked']==z['detected']==133 and
             z['worst']<.001 and z['minBroken']>0 for z in g),'WebGPU')
    doc=checks['gallery']
    runs=doc['runs']
    site=ROOT/'reports/v4_browser'
    require(not doc['errors'] and doc['bundle']==fingerprint(site/'field.html')!=doc['negative'],'gallery')
    require(len(runs)==len({r['end'] for r in runs})==215 and
            all(i==r['index'] and r['before']!=r['end']!=r['mutant'] and len(set(r['frames']))==2 for i,r in enumerate(runs)),'gallery states')
    for index in (0,1,3,4,12,18,23,30):
        for k,width in enumerate((1280,320)):
            require(fingerprint(site/f'field-{index}-{width}.png')==runs[index]['frames'][k],'capture')

def rebuild(blobs):
    c=load(CERT)
    validate(c)
    require(c['parent']==hashes(blobs),'parent drift')
    out=assemble(blobs,c['recipes'])
    require(c['material']==hashes(out),'training byte mismatch')
    return out


def exercise(d):
    """Replay the exact modules selected by the recipe book. Use a fresh directory."""
    from v4_ready import parent_corpus
    import v4_patterns_tasks as k, v4_patterns_gpu as gpu, v4_patterns_database as db
    import v4_patterns_art as art, v4_patterns_native as native
    import subprocess
    c=load(CERT)
    validate(c)
    _,blobs,_=parent_corpus()
    jobs={}
    require(hashes(assemble(blobs,c['recipes'],jobs))==c['material'],'assembly drift')
    d.mkdir(exist_ok=False)
    for key,work,items in [('ts',k.execute,jobs['ts']),('native',native.exercise,jobs['rust']),('db',db.exercise,jobs['db']),('gpu',gpu.exercise,c['recipes'])]:
        result=work(items)
        (d/(key+'-results.json')).write_text(json.dumps(result))
        require(result==c['checks'][key],key+' replay')
        print(key,result,flush=True)
    scene=d/'gallery'
    scene.mkdir()
    art.build(jobs['scenes'],scene)
    subprocess.run(['node',WEB/'field.cjs',scene.resolve()],check=True)
    def endpoints(doc):
        return [(x['before'],x['end'],x['mutant']) for x in doc['runs']]
    require(endpoints(load(scene/'field.json'))==endpoints(c['checks']['gallery']),'render drift')
    print('215 rendered endpoints and negative controls matched',flush=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['record','exercise','plan'])
    parser.add_argument('directory',type=Path)
    args=parser.parse_args()
    {'record':record,'exercise':exercise,'plan':start}[args.mode](args.directory)

