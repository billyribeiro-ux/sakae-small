"""Independent offline compatibility experiment. Preserves every first-pass decision."""
from base6 import *
from score6 import judge,checks
import time
sys.path.insert(0,str(ROOT/'runtime/v4_round6'))
from local_modules import localize


def cases(base):
    for name in ['fresh']:
        for t in panel(name):
            if t['track'] in ['3d','motion','layout','svelte'] and 'html fence' in t['prompt'].lower():
                yield t,name,base/name/(t['id']+'.answer.json')


def summary(base):
    results={}
    for task,name,p in cases(base):
        k=task['id']
        record=read(p)
        alt=localize(record['text'])
        if alt==record['text']:continue
        doc=read(base/'compat'/(k+'.json'))
        g=doc['grade']
        require(doc['original']==digest(record) and doc['source']==sha(alt.encode()) and doc['text']==alt
                and doc['panel']==name and g['passed'] is (g['reason']=='behavior_verified'),k)
        n=sum(checks.verify_frames(r['frames'],base/'compat/frames') for r in g.get('runs',[]))
        results[k]=dict(panel=name,passed=g['passed'],reason=g['reason'],frames=n,hash=digest(doc))
    return dict(post_hoc=True,affects_score=False,examined=len(list(cases(base))),results=results)


def run(base):
    folder=base/'compat'
    folder.mkdir(exist_ok=True)
    end=time.monotonic()+7200
    for t,name,p in sorted(cases(base),key=lambda entry:not entry[2].is_file()):
        k=t['id']
        if (folder/(k+'.json')).exists():continue
        while not p.is_file():
            require(time.monotonic()<end,k)
            time.sleep(4)
        record=read(p)
        alt=localize(record['text'])
        if alt==record['text']:continue
        g=judge(t,alt,read((PREV if name=='retry' else HERE)/'private.json')[k],folder,name=='fresh')
        put(folder/(k+'.json'),dict(panel=name,original=digest(record),source=sha(alt.encode()),text=alt,grade=g))
        print(k,g['passed'],g['reason'][:150],flush=True)
    d=summary(base)
    put(REPORT/'compatibility.json',d)
    print(d['examined'],'inspected',len(d['results']),'changed')


if __name__=='__main__':run(Path(sys.argv[1]))
