"""Test independent replacement files for the fresh failures after submission. Exclude from generalization scores."""
from base6 import *
from lessons6 import production
from score6 import judge,checks

ROOT_FILES=HERE/'followup'
GROUPS=dict(systems=('rust_build','rust_repair','wasm32','ts_repair','review','shipping'),
            mesh=('3d',),movement=('motion',),ui=('svelte',),dialog=('layout',))


def candidates():
    materials=read(HERE/'private.json')
    for t in panel('fresh'):
        k=t['id']
        oracle=materials[k]
        lang='svelte' if oracle.get('component') else dict(
            ts_repair='ts',shipping='json',review='json',rust_build='rust',rust_repair='rust',wasm32='rust').get(t['track'],'html')
        path=ROOT_FILES/(k+'.'+('rs' if lang=='rust' else lang))
        if path.exists():yield t,oracle,path,lang


def check(base,groups):
    out=base/'followup'
    out.mkdir(exist_ok=True)
    for t,o,path,lang in candidates():
        if not any(t['track'] in GROUPS[group] for group in groups):continue
        k=t['id']
        require(not read(base/'fresh'/(k+'.grade.json'))['grade']['passed'],k)
        raw=path.read_text().strip()
        text=raw if lang=='json' else '```'+lang+'\n'+raw+'\n```'
        g=judge(t,text,o,out,True)
        print(k,g['passed'],g['reason'][:195],flush=True)
        if g.get('evidence'):print(g['evidence'][:460],flush=True)
        save(out/(k+'.json'),dict(source=filehash(path),task=digest(t),oracle=digest(o),grade=g))


def summary(base):
    index={}
    observations=frames=0
    paths=set()
    for t,o,path,lang in candidates():
        k=t['id']
        record=read(base/'followup'/(k+'.json'))
        paths.add(path.name)
        g=record['grade']
        require(record['source']==filehash(path) and record['task']==digest(t)
                and record['oracle']==digest(o) and g['passed'] is True,k+' repair')
        n=dict(review=1,shipping=1,ts_repair=1,rust_build=0,rust_repair=0,wasm32=0,**{'3d':3}).get(t['track'],9)
        require(len(g.get('runs',[]))==n and not g.get('warnings'),k)
        for r in g.get('runs',[]):
            require(not r['network'] and not r['errors'] and not r['issues'],k+' browser')
            frames+=checks.verify_frames(r['frames'],base/'followup/frames')
            observations+=1
        index[k]=dict(track=t['track'],file=path.name,sha256=filehash(path),outcome=g['reason'],record=digest(record))
    require(paths=={p.name for p in ROOT_FILES.iterdir()} and set(index)=={k for k,g in read(REPORT/'fresh.json')['decisions'].items() if not g['passed']},'coverage')
    return dict(authored=True,model_score=False,training_examples=False,fixes=index,production=production(base,True),
                observations=observations,frames=frames)


if __name__=='__main__':
    if sys.argv[2]=='summary':put(REPORT/'followup.json',summary(Path(sys.argv[1])))
    else:check(Path(sys.argv[1]),sys.argv[2:])

