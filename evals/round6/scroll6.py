"""Check measured movement at intermediate positions, on the way back, and in reduced motion."""
from base6 import *
from math import isfinite

POINTS=(0,.17,.39,.61,.83,1,.5,0)
SPEC={'sail':(136,619,HERE/'pairs/sail.html'),'ascent':(370,-260,PREV/'studies/ascent.html'),
      'shaft':(0,324,HERE/'followup/shaft.html'),'terrain':(130,270,HERE/'repairs/terrain.html')}


def motion(record):
    start,distance,_=SPEC[record['key']]
    points=record['samples']
    require(len(points)==len(POINTS),'scroll sample count')
    for target,sample in zip(POINTS,points,strict=True):
        p=sample['p']
        require(all(isfinite(sample[k]) for k in ['value','p','extent','decoration']) and
                abs(p-target)<.01 and sample['pinned'] is True and sample['extent']>=1640,'lost scroll range')
        if record['reduced']:require(abs(sample['decoration'])<.01,'unwanted parallax')
    return all(abs(s['value']-(start+distance*s['p']))<1.2 for s in points)


def summary(base):
    docs={}
    for engine in ['chromium','webkit','firefox']:
        path=base/'scroll'/(engine+'.json')
        required={(k,v,w,r) for k in SPEC for v in range(2 if k=='sail' else 1) for w in [360,1280] for r in [True,False]}
        for item in read(path):
            k,v=item['key'],item['variant']
            required.remove((k,v,item['width'],item['reduced']))
            text=SPEC[k][2].read_text()
            if v:
                from preferences6 import make
                text=make('sail')[-1].removeprefix('```html\n').removesuffix('```')
            require(sha(text.encode())==item['source'] and motion(item) is item['passed'] is (v==0),k+' trajectory')
        require(not required,'incomplete motion controls')
        docs[engine]=filehash(path)
    return dict(interactions=60,samples=480,correct=48,broken=12,evidence=docs,
                test=filehash(HERE/'scroll6.cjs'),validator=filehash(HERE/'scroll6.py'))


if __name__=='__main__':put(REPORT/'scroll.json',summary(Path(sys.argv[1])))
