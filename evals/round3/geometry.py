"""Supplementary 3D-only regression tests. Measure the canvas, ignoring button and label changes."""
from decode import HERE,ROOT,Path,sha,sys,json,require
from stage import ART,SOURCE,replace,block
from judge import visual,probe
from report import verify_frames


def worker():
    # Keep the original projection test. Instancing supplies object transforms as
    # vertex attributes rather than one model-view matrix upload for each object.
    web=(HERE/'web.cjs').read_text()
    web=replace(web,"path.resolve(__dirname,'../../toolchains/v4/web')","process.env.VERIFIER_DIR")
    web=replace(web,'draws:0,perspective:0','draws:0,instances:0,perspective:0')
    web=replace(web,'window.__probe.draws++;', '''window.__probe.draws++;
        if(key.endsWith("Instanced"))window.__probe.instances=Math.max(window.__probe.instances,args.at(-1));''')
    web=replace(web,'draws:__probe.draws,','draws:__probe.draws,instances:__probe.instances,')
    web=replace(web,'result.gl.matrices>=3','(result.gl.matrices>=3||result.gl.instances>=3)')
    return replace(web,'const bytes=await page.screenshot({timeout:3200,animations:', '''const clip=await page.locator("canvas").first().boundingBox()
    if(!clip || clip.width<64 || clip.height<64)throw Error("missing canvas")
    const bytes=await page.screenshot({clip,timeout:3200,animations:''')


def exercise(base):
    dest=base/'diagnostics/canvas'
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'web.cjs').write_text(worker())
    visual.HERE=dest
    old=json.loads((HERE.parent/'blind/private.json').read_bytes())
    jobs=[]
    for k in ['prism','dock','record','fan','aperture','spiral']:
        if k in ART:cfg=ART[k]
        elif k=='fan':cfg=probe.contracts[k]
        else:cfg=None
        o=dict(title=cfg[1],button=cfg[2],output=cfg[3],kind='toggle') if cfg else old[k]
        ext='svelte' if k in ('fan','spiral') else 'html'
        folder=SOURCE if k in ART else ROOT/'reports/round3/repairs'
        src=(folder/(k+'.'+ext)).read_text()
        jobs.append((k,o|dict(component=ext=='svelte'),src,True))
    _,o,src,_=jobs[-1]
    src=replace(replace(src,'    shaft.position.y=.10',''),'      stand.rotation.y=-.56+.62*p','')
    jobs.append(('instanceonly',o,src,True))
    jobs.append(('static',o,replace(src,'(i-8.5)*.24*p','0'),False))
    for k,o,source,ok in jobs:
        ext='svelte' if o['component'] else 'html'
        g=visual.browser(dict(id=k,track='3d'),block(ext,source),o,dest)
        print(k,g['passed'],g['reason'][:110],flush=True)
        for run in g.get('runs',[]):verify_frames(run['frames'],dest/'frames')
        (dest/(k+'.json')).write_text(json.dumps(dict(source=sha(source.encode()),grade=g,expected=ok),indent=2)+'\n')
        require(g['passed'] is ok and len(g['runs'])==3,k)
        if k=='instanceonly':require(all(r['gl']['instances']==18 and r['gl']['matrices']<3 for r in g['runs']),k)
        if not ok:require('insufficient change' in g['reason'],k)


if __name__=='__main__':exercise(Path(sys.argv[1]))

