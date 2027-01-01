"""New visual demonstrations kept separate from the already sealed release."""
from shared import *
from score5 import judge,checks
from v4_similarity import grams,targets,question
from itertools import combinations

ART={
'radio':('3d','Shortwave','Explode case','Layers separated','toggle',[],
         'For a museum of industrial design, make a warm mustard product plate. Show a small portable radio in perspective, with an instanced perforated grille, a dial, a driver and a copper coil. Disassemble the front and back along the depth axis and let me reassemble them. Use a bare three import, resize to the space available and render on demand.',
         'paint(from+(goal-from)*u*u*(3-2*u))','paint(0)'),
'lotus':('3d','Night bloom','Unfold petals','In flower','toggle',[],
         'A kinetic sculpture for a dark botanical journal. Construct three tiers of curved flower petals with custom indexed Three.js geometry, local three import, and a real perspective camera. Open the petals in a wave from outside in, then let me reverse the movement from any position using a paused GSAP tween.',
         'draw(this.targets()[0].v)','draw(0)'),
'loom':('motion','Flying shuttle','Pass shuttle','Weft inserted','gsap',[],
        'Make an interactive weaving lesson with a wooden bobbin, red thread, warp and reeds drawn in inline SVG. Use a 650 ms GSAP timeline to pass the shuttle from one side of the loom to the other as the thread unwinds. A second press should reverse from wherever it is.',
        'sweep.play()','sweep.pause(0)'),
'ascent':('motion','Balloon log','Show altitude','Altitude visible','scroll',[],
          'Design a pale illustrated flight log. Map at least three screens of native scrolling to the vertical path of a striped balloon through the clouds in a sticky SVG. Include a reversible altitude overlay. Keep artwork in view, support reverse scrolling and remove decorative parallax under reduced motion.',
          'draw(distance)','draw(0)'),
'wall':('layout','The traverse','Route notes','North face','toggle',['V4','Heel hook'],
         'Build a phone-first bouldering route guide. Draw a climbing wall and mark a continuous route across it with distinctive high-contrast holds. Open the ascent notes in a labelled native dialog containing “North face”, “V4” and “Heel hook”. Keep focus inside until Escape or dismissal and return focus to the trigger.',
         'Heel hook','Toe hook'),
'press':('layout','Edition 08','Pickup options','Pickup details','toggle',['Studio B','17 June'],
         'I need a quiet, typographic print sale for a numbered cyanotype. Illustrate a fern in white on indigo with locally generated vector branches. A pickup button should open a named modal with “Pickup details”, “Studio B” and “17 June”. Restore keyboard focus on close and let Escape work.',
         'Studio B','Studio C')}
OUT=ROOT/'data/sakae_mini_v4_round5_studies'


def make(k):
    track,title,button,output,kind,details,brief,a,b=ART[k]
    instructions=f' Use “{title}” as the h1, “{button}” as the native button label and reveal “{output}” on activation.'
    if track!='layout':instructions+=' Keep the interaction reversible, with immediate state changes for reduced motion.'
    if k in ('loom','lotus'):instructions+=' GSAP is preloaded as window.gsap.'
    prompt=brief+instructions+' Return one complete offline page in an html fence. No external assets.'
    oracle=dict(title=title,button=button,output=output,kind=kind,component=False,details=details)
    text=(HERE/'studies'/(k+'.html')).read_text()
    require(text.count(a)==1,k+' mutation')
    good='```html\n'+text+'```'
    bad=good.replace(a,b)
    task=dict(id='design_'+k,track=track,prompt=prompt)
    row=dict(id=task['id'],mode='instruct',pillar=track,topic=k,messages=[dict(role='user',content=prompt),dict(role='assistant',content=good)])
    return row,task,oracle,good,bad


def exercise(base,keys):
    folder=base/'studies'
    folder.mkdir(exist_ok=True)
    for k in keys:
        row,t,o,good,bad=make(k)
        tests={}
        for want,source in [(True,good),(False,bad)]:
            g=judge(t,source,o,folder/str(want),True)
            print(k,want,g['passed'],g['reason'][:160],flush=True)
            tests[str(want)]=dict(source=sha(source.encode()),grade=g)
        save(folder/(k+'.json'),dict(inputs=digest([row,t,o]),tests=tests))


def review(base):
    records={}
    for k,(track,*_) in ART.items():
        row,t,o,good,bad=make(k)
        record=read(base/'studies'/(k+'.json'))
        require(record['inputs']==digest([row,t,o]),k)
        proof={}
        for want,src in [(True,good),(False,bad)]:
            d=record['tests'][str(want)]
            g=d['grade']
            require(d['source']==sha(src.encode()) and g['passed'] is want and len(g.get('runs',[]))==(3 if track=='3d' else 9)
                    and not g['warnings'] and all(not r['network'] and not r['errors'] for r in g['runs']),k+' behavior')
            frames=sum(checks.verify_frames(r['frames'],base/'studies'/str(want)/'frames') for r in g['runs'])
            proof[str(want)]=dict(frames=frames,runs=len(g['runs']),reason=g['reason'])
        records[k]=dict(hash=digest(record),checks=proof)
    return records


if __name__=='__main__' and sys.argv[2]=='exercise':exercise(Path(sys.argv[1]),sys.argv[3:])

def samples():
    return [make(k)[0] for k in ART]


def separate():
    from seal5 import older
    older.DATA=DATA
    seq=[dict(id=r['id']+s,prompt=f(r)) for r in samples() for s,f in [('_brief',question),('_file',targets)]]
    corpus=older.audit(seq)
    other=[r['prompt'] for study in ['firstpass','blind','stackprobe','round3','round4','round5']
           for r in rows(HERE.parent/study/'briefs.jsonl')]
    other.extend(p.read_text() for p in (HERE/'repairs').iterdir())
    candidates=[grams(r['prompt']) for r in seq]
    highest=0
    for value in other:
        b=grams(value)
        highest=max(highest,max(len(a&b)/len(a|b) for a in candidates))
    require(highest<.8 and corpus['highest']<.8,'study overlap')
    return dict(other=len(other),highest=highest,corpus=corpus)


def encode(base):
    import sft
    from transformers import AutoProcessor
    processor=AutoProcessor.from_pretrained(base/'model',local_files_only=True)
    tok=processor.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    stats={}
    for r in samples():
        b=sft.encode_row(r,processor,prefix,tok.eos_token_id,24576,DATA/'vlm_images')
        mask=b['labels']!=-100
        require(mask.any() and (b['labels'][mask]==b['input_ids'][mask]).all(),r['id']+' labels')
        stats[r['id']]=dict(tokens=b['input_ids'].shape[-1],supervised=int(mask.sum()),row=digest(r))
    return stats


def verify(base):
    doc=read(OUT/'verification.json')
    require(doc['active'] is False and doc['parent']==filehash(DATA/RECEIPT) and
            doc['source']==filehash(HERE/'studies5.py') and doc['checks']==review(base) and
            doc['file']==filehash(OUT/'sft_additions.jsonl') and rows(OUT/'sft_additions.jsonl')==samples(),
            'study verification')
    require(doc['screen']['highest']<.8 and doc['screen']['corpus']['highest']<.8,'study overlap')
    for item in samples():
        stat=doc['encoding'][item['id']]
        require(stat['row']==digest(item) and 0<stat['supervised']<stat['tokens']<=24576,'training encoding')


def publish(base):
    records=review(base)
    tokens=encode(base)
    screen=separate()
    OUT.mkdir()
    file=OUT/'sft_additions.jsonl'
    file.write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in samples()))
    put(OUT/'verification.json',dict(active=False,parent=filehash(DATA/RECEIPT),source=filehash(HERE/'studies5.py'),
        checks=records,file=filehash(file),encoding=tokens,screen=screen))
    verify(base)
    print('PASS',len(tokens),max(r['tokens'] for r in tokens.values()),screen['highest'],screen['corpus']['highest'])


if __name__=='__main__' and sys.argv[2]=='publish':publish(Path(sys.argv[1]))
