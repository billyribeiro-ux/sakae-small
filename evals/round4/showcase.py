"""Independent Svelte interaction studies. The holdout runner receives none of these sources."""
from experiment import *
from checks import grade,verify_frames

ART={
'optic':('3d','Prism 42','Separate rings','Seven rings separated',
         'Design a precision optics catalog plate. Use a real Three.js perspective camera, seven tilted metal rings, orange gaskets and a blue glass core. Give the viewer a reversible exploded view. Retarget midflight, handle resize and motion preference changes and free all GPU resources when unmounted.',
         '(.365 + .37 * p)','(.365 + .37 * 0)','-.69 - .24 * p','-.69 - .24 * 0','.25 + .33 * p','.25 + .33 * 0'),
'basin':('motion','Low water','Read the key','Ochre marks the floodplain',
         'Make a scrolling field guide. An original pinned SVG river print with layered mountains should evolve with scroll across three view heights. Track scroll in both directions without lag. Under reduced motion switch between three still compositions. Provide a toggle for the legend.',
         'progress = motion.matches ? Math.round(p * 2) / 2 : p','progress = motion.matches ? 0 : p'),
'folio':('layout','Forms in ink','View edition','Edition notes',
         'Art direct a printmaker’s exhibition using a custom geometric diptych and strong editorial typography. Open a named native modal with the medium “Relief print” and dimensions “50 × 70 cm”. Restore keyboard focus on dismissal, prevent overflow and adapt the work to phones.',
         '50 × 70 cm','50 × 70 mm')
}


def example(k):
    track,title,button,output,brief,*changes=ART[k]
    config=dict(title=title,button=button,output=output,component=True)
    if k=='basin':config['kind']='scroll'
    if k=='folio':config['details']=['Relief print','50 × 70 cm']
    prompt=(brief+f' Use “{title}” as the h1. The “{button}” button reveals “{output}”. '
            'Return one standalone Svelte 5 component in a svelte fence. Use strict TypeScript, keyboard controls, local assets only and respect reduced motion.')
    good=(HERE/'showcase'/(k+'.svelte')).read_text().strip()
    bad=good
    for a,b in zip(changes[::2],changes[1::2],strict=True):
        require(bad.count(a)==1,k+' mutation')
        bad=bad.replace(a,b)
    return dict(id='atelier_'+k,track=track,prompt=prompt),config,good,bad


def evaluate(base,k):
    task,config,good,bad=example(k)
    folder=base/'atelier'
    folder.mkdir(exist_ok=True)
    result=dict(prompt=digest(task),config=digest(config))
    for code,ok in ((good,True),(bad,False)):
        g=grade(task,'```svelte\n'+code+'\n```',config,folder/str(ok))
        print(k,ok,g['passed'],g['reason'][:280],flush=True)
        result[str(ok)]=dict(code=sha(code.encode()),grade=g)
        if g['passed']!=ok:break
    (folder/(k+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    verify(base,k)


def verify(base,k):
    t,config,good,bad=example(k)
    path=base/'atelier'/(k+'.json')
    r=read(path)
    require(digest(t)==r['prompt'] and digest(config)==r['config'],k)
    for source,ok in ((good,True),(bad,False)):
        obj=r[str(ok)]
        g=obj['grade']
        require(sha(source.encode())==obj['code'] and g['passed'] is ok and
                len(g.get('runs',[]))==(3 if k=='optic' else 9) and not g['warnings'],k+' grade')
        for obs in g['runs']:
            require(not obs['network'] and not obs['errors'],k+' unexpected failures')
            verify_frames(obs['frames'],path.parent/str(ok)/'frames')
        if not ok:require(('dialog content' if k=='folio' else 'insufficient change') in g['reason'],k+' wrong defect')
    return dict(id=t['id'],mode='instruct',pillar='svelte5',topic=k,
                messages=[dict(role='user',content=t['prompt']),dict(role='assistant',content='```svelte\n'+good+'\n```')])


if __name__=='__main__':
    for key in sys.argv[2:]:evaluate(Path(sys.argv[1]),key)

