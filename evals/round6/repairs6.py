"""Test independent replacement files for the previous 23 failures. Exclude from generalization scores."""
from base6 import *
from score6 import judge,checks

ROOT_FILES=HERE/'repairs'
GROUPS=dict(systems=('rust_build','rust_repair','wasm32','ts_repair','review','shipping'),
            mesh=('3d',),movement=('motion',),ui=('svelte',),dialog=('layout',))


def candidates():
    materials=read(PREV/'private.json')
    for t in panel('retry'):
        k=t['id']
        oracle=materials[k]
        lang='svelte' if oracle.get('component') else dict(
            ts_repair='ts',shipping='json',review='json',rust_build='rust',rust_repair='rust',wasm32='rust').get(t['track'],'html')
        path=ROOT_FILES/(k+'.'+('rs' if lang=='rust' else lang))
        yield t,oracle,path,lang


def check(base,groups):
    out=base/'repairs'
    out.mkdir(exist_ok=True)
    for t,o,path,lang in candidates():
        if not any(t['track'] in GROUPS[group] for group in groups):continue
        k=t['id']
        raw=path.read_text().strip()
        text=raw if lang=='json' else '```'+lang+'\n'+raw+'\n```'
        g=judge(t,text,o,out,False)
        print(k,g['passed'],g['reason'][:195],flush=True)
        if g.get('evidence'):print(g['evidence'][:460],flush=True)
        save(out/(k+'.json'),dict(source=filehash(path),task=digest(t),oracle=digest(o),grade=g))


def summary(base):
    index={}
    observations=frames=0
    paths=set()
    for t,o,path,lang in candidates():
        k=t['id']
        record=read(base/'repairs'/(k+'.json'))
        paths.add(path.name)
        g=record['grade']
        require(record['source']==filehash(path) and record['task']==digest(t)
                and record['oracle']==digest(o) and g['passed'] is True,k+' repair')
        n=dict(review=1,shipping=1,ts_repair=1,rust_build=0,rust_repair=0,wasm32=0,**{'3d':3}).get(t['track'],9)
        require(len(g.get('runs',[]))==n and not g.get('warnings'),k)
        for r in g.get('runs',[]):
            require(not r['network'] and not r['errors'] and not r['issues'],k+' browser')
            frames+=checks.verify_frames(r['frames'],base/'repairs/frames')
            observations+=1
        index[k]=dict(track=t['track'],file=path.name,sha256=filehash(path),outcome=g['reason'],record=digest(record))
    require(paths=={p.name for p in ROOT_FILES.iterdir()} and len(index)==23,'coverage')
    return dict(authored=True,model_score=False,training_examples=False,repairs=index,
                observations=observations,frames=frames)


if __name__=='__main__':
    if sys.argv[2]=='summary':put(REPORT/'repairs.json',summary(Path(sys.argv[1])))
    else:check(Path(sys.argv[1]),sys.argv[2:])

