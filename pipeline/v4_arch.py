"""Final training view. Keep the previous release reproducible and frozen."""
from pathlib import Path
from collections import Counter,defaultdict
import json,itertools
from v4_patterns import (ROOT,FILES,read_rows,require,targets,question,load,digest,hashes,
                         near,shape,payload,clean,Tracker,WEB)
import v4_arch_kernels as kernels
import v4_strategies as strategies
import subprocess

BOOK=ROOT/'reports/v4_architecture.json'

def peers(rows,only=None):
    rows=list(rows)
    def project(texts,idx):
        out=[rows[j]['id'] for j in idx]
        return {(out[i],out[j]) for i,j,_ in near([texts[j] for j in idx])}
    result={}
    if only!='code':
        result['question']=project([question(r) for r in rows],range(len(rows)))
    if only=='prompt':return result
    for negative,label in [(False,'chosen'),(True,'rejected')]:
        entries=[(i,r['rejected'].split('</think>')[-1].strip() if negative else targets(r))
                 for i,r in enumerate(rows) if not negative or 'rejected' in r]
        texts={i:t for i,t in entries if not clean(t)}
        result[label]=project(texts,list(texts))
        code={i:payload(t) for i,t in texts.items() if payload(t).strip()}
        result[label+'_code']=project(code,list(code))
        bins=defaultdict(list)
        for i,t in texts.items():
            sig=shape(t)
            if sig:bins[sig].append(rows[i]['id'])
        result[label+'_structure']={(b,a) for ids in bins.values() for a,b in itertools.combinations(ids,2)}
    return result

def flatten(report):
    return {pair for ps in report.values() for pair in ps}

def apply(rows,updates):
    return [updates.get(r['id'],r) for r in rows]

def gate_search(rows,ids,options,unique_prompts=True):
    """Compare a replacement to every active answer on both sides before committing."""
    gates=[Tracker() for _ in range(5)]
    def accept(r):
        yes=targets(r)
        no=r.get('rejected','').split('</think>')[-1].strip()
        checks=[]
        for i,t in enumerate([question(r) if unique_prompts else '',yes,payload(yes),no,payload(no)]):
            if not t.strip() or (i and clean(t)):continue
            sig=gates[i].signature(t,syntax=i in (1,3))
            if sig is None:return False
            checks.append((gates[i],sig))
        for g,sig in checks:g.add(sig)
        return True
    for r in rows:
        if r['id'] not in ids:require(accept(r),'unchanged conflict '+r['id'])
    return {r['id']:next((key for key,new in options(r) if accept(new)),None) for r in rows if r['id'] in ids}

def solve_ts(rows,directory):
    out,_=kernels.build(rows,{})
    after=apply(rows,out)
    stats=peers(after)
    pairs=flatten({k:v for k,v in stats.items() if k!='question'})
    pairs.update((a,b) for a,b in stats['question'] if a in out or b in out)
    print({k:len(v) for k,v in stats.items()},len(pairs),flush=True)
    (directory/'tspairs.json').write_text(json.dumps(sorted(pairs)))


def screen_ts(rows,directory):
    out,_=kernels.build(rows,{})
    book=kernels.recipes()
    pool=kernels.catalog()
    source={r['id']:r for r in rows}
    def options(r):
        rid=r['id']
        m=book[rid]
        c=pool[m['name']]
        for i in range(8):
            style=kernels.choose(rid,i)
            yield style,kernels.substitute(source[rid],c,kernels.change(c,style),m)
    chosen=gate_search(list(out.values()),set(book),options)
    missing=[k for k,v in chosen.items() if v is None]
    print('missing',len(missing),missing[:8],flush=True)
    (directory/'ts.json').write_text(json.dumps(chosen))
    if not missing:
        patched,jobs=kernels.build(rows,chosen)
        stats=kernels.tasks.execute(jobs)
        print(stats,flush=True)
        (directory/'kernel-results.json').write_text(json.dumps(stats))


def inventory(d):
    return {key:load(d/(key+'.json')) for key in ('selected','ts','styles','panelbook')}

def produce(rows,choices,work=None):
    from v4_arch_scenes import generate as scenes
    from v4_arch_panels import generate as panels
    from v4_arch_prompts import generate as tasks
    a,units=kernels.build(rows,choices['ts'])
    b,slides=scenes(rows,choices['styles'])
    c,apps=panels(rows,choices['panelbook'])
    v,edits=tasks(rows,choices['selected'])
    from v4_arch_prompts import print_rows
    pictures=print_rows(rows)
    updated={**a,**b,**c,**v,**pictures}
    require(len(updated)==len(a)+len(b)+len(c)+len(v)+len(pictures)==2074,'wrong cohort')
    if work is not None:work.update(kernels=units,slides=slides,panels=apps,reviews=edits)
    return updated

def render(blobs,choices,work=None):
    out=produce(read_rows(blobs),choices,work)
    def rewrite(line):
        row=json.loads(line)
        rid=row['id']
        if rid not in out or row==out[rid]:return line
        new=out[rid]
        require(new['id']==rid and row.get('images')==new.get('images') and
                row.get('category')==new.get('category'),rid)
        return (json.dumps(new,ensure_ascii=False,separators=(',',':'))+'\n').encode()
    return {k:b''.join(rewrite(x) for x in body.splitlines(keepends=True)) if k in FILES else body for k,body in blobs.items()}


def prompts(rows):
    from v4_variety import text_only
    return dict(full=len(list(near([question(r) for r in rows]))),
                text=len(list(near([text_only(r) if r.get('images') else question(r) for r in rows]))))

def styles(options):
    book=kernels.recipes()
    pool=kernels.catalog()
    dist={k:Counter() for k in kernels.FAMILIES}
    for rid,index in options['ts'].items():
        kind=pool[book[rid]['name']]['kind']
        dist[kind]['/'.join(map(str,index))]+=1
    for group,names in [('styles',['composition','lens','clock']),('panelbook',['control','presentation','summary'])]:
        for i,dimension in enumerate(names):
            dist[dimension]=Counter(str(x[i]) for x in options[group].values())
    # Flat drawings do not use a projection. Exclude them from lens totals.
    from v4_patterns import CERT
    for rid,rec in load(CERT)['recipes'].items():
        if rec['kind']=='gallery' and rec['genre']!='mesh':
            key='pattern_'+digest(rid)[:20]
            dist['lens'][str(options['styles'][key][1])]-=1
    return dist

def profiles(units):
    source=[case['good'] for case,_ in units]
    result=subprocess.run(['node',WEB/'syntax-profiles.cjs'],input=json.dumps({'all':source}),
                          text=True,capture_output=True,check=True)
    stats=json.loads(result.stdout)['all']['statements']
    return {k:stats[k] for k in ('tasks','profiles','sharedPairs')}

def scene_profiles(slides):
    result=subprocess.run(['node',WEB/'syntax-profiles.cjs'],
        input=json.dumps({'scenes':[src for src,_,_ in slides]}),text=True,capture_output=True,check=True)
    return {key:{k:v for k,v in stats.items() if k!='sizes'}
            for key,stats in json.loads(result.stdout)['scenes'].items()}

def composition(d,engine):
    subprocess.run(['node',WEB/'composition.cjs',d/'scenes/field.html',d/'panels/field.html',
                    d/('comp-'+engine+'.json'),'verify',engine],check=True)
    return load(d/('comp-'+engine+'.json'))

def validate(c):
    require(c['schema']==2 and c['before']==dict(full=456,text=470)
            and c['after']==dict(full=0,text=0),'prompt neighbors')
    require(c['changed']==dict(zip(FILES,[1285,733])) and len(set(c['updated']))==len(c['updated'])==2018,
            'missing changes')
    require(c['overlap']=={s+kind:0 for s in ('chosen','rejected') for kind in ('','_code','_structure')},'answer reuse')
    opt=c['choices']
    require({k:len(v) for k,v in opt.items()}==dict(selected=358,ts=1440,styles=215,panelbook=54),'incomplete selection')
    require(c['distribution']==styles(opt) and {k:len(v) for k,v in c['distribution'].items()}==
            dict(service=619,spatial=585,layout=236,composition=8,lens=8,clock=3,control=10,presentation=8,summary=8),'lost coverage')
    require(sum(c['distribution']['lens'].values())==143 and min(c['distribution']['lens'].values())>0,'camera coverage')
    e=c['checks']
    require(e['ts']==dict(service=619,spatial=585,layout=236,probes=41524,caught=1440) and e['reviews']==136,'test count')
    require(e['profiles']==dict(tasks=1440,profiles=1440,sharedPairs=0),'shared implementation structures')
    scene=e['scene_profiles']
    require(scene['statements']==dict(tasks=215,profiles=215,sharedPairs=0)
            and scene['elements']['tasks']==scene['layout']['tasks']==215
            and scene['elements']['sharedPairs']<=70 and scene['layout']['sharedPairs']<=320,
            'renderer diversity regression')
    grid=[(320,16),(390,16),(768,16),(900,16),(1440,16),(320,20),(900,20)]
    require(e['composition']==dict(engine=e['architecture']['engine'],cases=1883,errors=[],
            runs=[dict(type=k,width=w,font=f,count=n,problems={})
                  for k,n in [('scenes',215),('panels',54)] for w,f in grid]),'composition regression')
    require(set(e['engines'])=={'webkit','firefox'},'browser coverage')
    for name,run in e['engines'].items():
        require(run['engine'] and run==dict(e['composition'],engine=run['engine']),'composition '+name)
    require(len({e['composition']['engine'],*(r['engine'] for r in e['engines'].values())})==3,'missing engine')
    for key in ('architecture','panels'):
        doc=e[key]
        require(doc['bundle']==digest((ROOT/'reports/v4_browser'/(key+'.html')).read_bytes())
                and doc['errors']==[] and doc['engine']==e['architecture']['engine'],'bundle failure')
    frames=e['architecture']['runs']
    require([f['index'] for f in frames]==list(range(215)) and len({f['end'] for f in frames})==215
            and all(f['end'] not in (f['mutant'],f['before']) and len(set(f['frames']))==2 for f in frames),'motion failure')
    require(e['interrupt']==dict(focus=215,interrupted=69,remounted=146,errors=[]),'interrupt failure')
    panels=e['panels']['results']
    # The > vs >= mutant drops a zero-valued row at the initial slider minimum.
    # Faulty output must diverge from the correct list after the interaction.
    require(len({f['cycle'] for f in panels})==10,'missing control cycle')
    for u,v in itertools.combinations(range(3),2):
        require(len({(x[u],x[v]) for x in opt['panelbook'].values()})==54,'duplicate panel combination')
    require([f['i'] for f in panels]==list(range(54))
            and all(f['phone']['value']!=f['fault']['value'] and f['phone']['before']
                    for f in panels),'panel failure')

def rebuild(blobs,work=None):
    cert=load(BOOK)
    validate(cert)
    require(hashes(blobs)==cert['parent'],'parent drift')
    out=render(blobs,cert['choices'],work)
    require(hashes(out)==cert['material'],'architecture drift')
    return out

def record(d):
    import v4_ready as ready
    _,blobs,_=ready.pattern_corpus()
    choices=inventory(d)
    import v4_arch_prompts as reviews
    work={}
    out=render(blobs,choices,work)
    for k in FILES:require(out[k]==(d/('new-'+k)).read_bytes(),'evidence input '+k)
    prior,rows=map(read_rows,(blobs,out))
    updated=[a['id'] for a,b in zip(prior,rows,strict=True) if a!=b]
    changed={f:sum(a!=b for a,b in zip(blobs[f].splitlines(),out[f].splitlines(),strict=True)) for f in FILES}
    checks=dict(ts=kernels.tasks.execute(strategies.extra(work['kernels'])),reviews=reviews.check(work['reviews']),
                profiles=profiles(work['kernels']),scene_profiles=scene_profiles(work['slides']),composition=load(d/'comp-chromium.json'),
                engines={name:load(d/('comp-'+name+'.json')) for name in ('webkit','firefox')},
                architecture=load(d/'scenes/field.json'),interrupt=load(d/'scenes/interrupt.json'),
                panels=load(d/'panels/panels.json'))
    cert=dict(schema=2,choices=choices,distribution=styles(choices),checks=checks,updated=updated,changed=changed,
              before=prompts(prior),after=prompts(rows),overlap={k:len(v) for k,v in peers(rows,'code').items()},
              parent=hashes(blobs),material=hashes(out))
    print(cert['checks']['profiles'],cert['before'],cert['changed'],cert['after'],cert['overlap'],flush=True)
    validate(cert)
    ready.write(BOOK,cert)

def exercise(d):
    import v4_ready as ready, v4_arch_prompts as reviews
    import v4_arch_scenes as scenes, v4_arch_panels as panels
    import subprocess
    d.mkdir(exist_ok=False)
    work={}
    rebuild(ready.pattern_corpus()[1],work)
    cert=load(BOOK)
    proof=cert['checks']
    require(kernels.tasks.execute(strategies.extra(work['kernels']))==proof['ts'],'implementation probes')
    require(reviews.check(work['reviews'])==proof['reviews'],'review probes')
    print(proof['ts'],proof['reviews'],'reviews',flush=True)
    require(profiles(work['kernels'])==proof['profiles'],'structural profiles')
    require(scene_profiles(work['slides'])==proof['scene_profiles'],'rendering profiles')
    panel=panels.exercise(work['panels'],d/'panels')
    require(panel==proof['panels'],'UI replay drift')
    gallery=scenes.exercise(work['slides'],d/'scenes')
    require(gallery['bundle']==proof['architecture']['bundle'] and gallery['negative']==proof['architecture']['negative'],
            'source bundle drift')
    def settled(doc):return [(s['before'],s['end'],s['mutant']) for s in doc['runs']]
    require(settled(gallery)==settled(proof['architecture']),'interaction drift')
    subprocess.run(['node',WEB/'motion-interrupt.cjs',(d/'scenes').resolve()],check=True)
    require(load(d/'scenes/interrupt.json')==proof['interrupt'],'lost focus or interruption')
    for name,expected in {'chromium':proof['composition'],**proof['engines']}.items():
        require(composition(d,name)==expected,'composition drift '+name)
    print('Architecture replay passed')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['record','exercise'])
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    (exercise if args.command=='exercise' else record)(args.folder)

