"""Bind the approved code and interaction records to complete SFT messages."""
from experiment import *
from checks import verify_frames
import systems
import showcase


def samples(base):
    preview=read(base/'renders/production.json')
    require(preview['steps']==[['svelte-kit','sync'],['svelte-check','--tsconfig','tsconfig.json','--fail-on-warnings'],
        ['vp','lint','src','vite.config.ts'],['vp','build']],'incomplete production checks')
    require({(r['id'],r['width']) for r in preview['runs']}==
            {(k,w) for k in showcase.ART for w in (320,390,768,1280,1920)} and len(preview['runs'])==15,'viewport matrix')
    for r in preview['runs']:
        require(r['serverRendered'] and r['activated'] and min(r['size']['width'],r['size']['height'])>=44
                and verify_frames(r['frames'],base/'renders')==2 and
                r['frames']['before']['sha256']!=r['frames']['after']['sha256'],'render evidence')
    source={r['id']:r['sha256'] for r in preview['files']}
    for k in systems.UNITS:
        row=systems.verify(base,k)
        record=read(base/'systems'/(k+'.json'))
        yield row,dict(sha256=sha((base/'systems'/(k+'.json')).read_bytes()),positive=record['good']['reason'],
                       negative=record['bad']['reason'])
    for k in showcase.ART:
        require(source[k]==sha((HERE/'showcase'/(k+'.svelte')).read_bytes()),k+' production')
        row=showcase.verify(base,k)
        record=read(base/'atelier'/(k+'.json'))
        yield row,dict(sha256=sha((base/'atelier'/(k+'.json')).read_bytes()),positive=record['True']['grade']['reason'],
                       negative=record['False']['grade']['reason'],production=source[k],widths=5)


def supplement(base):
    staged=[]
    checks={}
    for row,check in samples(base):
        staged.append(row)
        checks[row['topic']]=check
    require(len(staged)==len(checks)==13,'independent lessons')
    return staged,checks
