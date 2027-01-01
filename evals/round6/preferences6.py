"""Stage new browser-validated preferences separately from the immutable release."""
from base6 import *
from score6 import judge,checks
from v4_similarity import grams,targets,question

OUT=ROOT/'data/sakae_mini_v4_round6_candidate'
ART={
'fan':('3d','Fold no. 8','Spread fan','Fan open','toggle',[],
       'Present a red lacquer folding fan as an interactive Three.js museum object. Use 16 sticks, pleated surfaces and a gold band that follows the paper. Swing the sticks around a single pin for 600 ms, allow a second press to reverse at any time and draw on demand. Use an import from three and the preloaded window.gsap.',
       'else if(open)unfold.play();','else if(open)unfold.reverse();'),
'plotter':('motion','One stroke','Run plot','Line drawn','gsap',[],
       'Make an illustrated XY plotter in SVG. Keep the pen carriage aligned with the ink along a curved path using getPointAtLength. Animate the 650 ms stroke using the preloaded window.gsap timeline. A second press should rewind the trace including mid-stroke.',
       'else stroke.reversed(!forward).paused(false);','else stroke.reversed(!forward).paused(true);'),
'sail':('motion','Blue Strait','Mark course','Course marked','scroll',[],
        'Illustrate a small boat in the style of a screen print. Pin the SVG and drive the crossing by native scroll over more than three viewport heights. Keep the trip reversible with no drift. Disable the decorative roll and parallax for reduced motion. Let the reader show and hide two course markers.',
        'const x=136+619*p;', 'const x=136+619*Math.floor(p);'),
'tides':('layout','The salt pans','Plan walk','South gate','toggle',['18:40','2.8 km'],
        'Create a responsive field guide for a sunset bird walk. Draw a large original egret in SVG over bands of reflected light. Open the meeting point in a named native modal with the time 18:40 and distance 2.8 km. Move focus inside, allow Escape, restore focus to the opener and support reopening.',
        'sheet.showModal()', 'sheet.show()'),
}

def make(k):
    track,title,button,output,kind,details,brief,a,b=ART[k]
    instructions=f' Use “{title}” as the h1, “{button}” as the native button label and reveal “{output}” on activation.'
    if track!='layout':instructions+=' Keep the interaction reversible, with immediate state changes for reduced motion.'
    prompt=brief+instructions+' Return one complete offline page in an html fence. No external assets.'
    oracle=dict(title=title,button=button,output=output,kind=kind,component=False,details=details)
    text=(HERE/'pairs'/(k+'.html')).read_text()
    require(text.count(a)==1,k+' mutation')
    good='```html\n'+text+'```'
    bad=good.replace(a,b)
    task=dict(id='interaction_'+k,track=track,prompt=prompt)
    marker='<think>\n\n</think>\n\n'
    row=dict(id=task['id'],category='visual_interaction',prompt_messages=[dict(role='user',content=prompt)],
             chosen=marker+good,rejected=marker+bad)
    return row,task,oracle,good,bad


def exercise(base,keys):
    folder=base/'preference-probes'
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
    from scroll6 import summary
    require(summary(base)==read(REPORT/"scroll.json"),"subject motion check")
    records={}
    for k,(track,*_) in ART.items():
        row,t,o,good,bad=make(k)
        record=read(base/'preference-probes'/(k+'.json'))
        require(record['inputs']==digest([row,t,o]),k)
        proof={}
        for want,src in [(True,good),(False,bad)]:
            d=record['tests'][str(want)]
            g=d['grade']
            require(d['source']==sha(src.encode()) and g['passed'] is (want or k=='sail') and len(g.get('runs',[]))==(3 if track=='3d' else 9)
                    and not g['warnings'] and all(not r['network'] and not r['errors'] for r in g['runs']),k+' behavior')
            frames=sum(checks.verify_frames(r['frames'],base/'preference-probes'/str(want)/'frames') for r in g['runs'])
            proof[str(want)]=dict(frames=frames,runs=len(g['runs']),browser=g['passed'],reason=g['reason'],
                                  subject_motion=want if k=='sail' else None,accepted=g['passed'] and (k!='sail' or want))
        records[k]=dict(hash=digest(record),checks=proof)
    return records


if __name__=='__main__' and sys.argv[2]=='exercise':exercise(Path(sys.argv[1]),sys.argv[3:])


def rows4():
    pairs=[]
    for k in ART:
        candidate=make(k)[0]
        # A blank line is tokenized differently from the inference prefix.
        # Attach the same public title to both sides and preserve the verified HTML byte for byte.
        for side in ('chosen','rejected'):
            text=candidate[side]
            candidate[side]=text.replace('<think>\n\n</think>',f'<think>\n{ART[k][1]}\n</think>',1)
            require(text.split('</think>')[1]==candidate[side].split('</think>')[1],'visible answer drift')
        pairs.append(candidate)
    return pairs


def separate():
    from seal6 import older
    older.DATA=DATA
    inputs=[dict(id=r['id']+suffix,prompt=method(r)) for r in rows4()
            for suffix,method in [('_brief',question),('_source',targets)]]
    result=older.audit(inputs)
    additional=[t['prompt'] for study in ('firstpass','blind','stackprobe','round3','round4','round5','round6')
                for t in rows(HERE.parent/study/'briefs.jsonl')]
    for folder in [PREV/'repairs',HERE/'repairs',HERE/'followup']:
        additional.extend(p.read_text() for p in folder.iterdir() if p.is_file())
    candidates=[grams(r['prompt']) for r in inputs]
    largest=max(len(a&b)/len(a|b) for a in map(grams,additional) for b in candidates)
    require(largest<.8 and result['highest']<.8,'near duplicate')
    return dict(corpus=result,additional_max=largest,compared=len(additional))


def encode(base):
    from dpo_train_v4 import encode_pair
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(base/'model',local_files_only=True)
    table={}
    for row in rows4():
        p,c,r=encode_pair(tok,row,20480)
        require(c!=r and min(len(p),len(c),len(r))>0,'bad target')
        table[row['id']]=dict(prompt=len(p),chosen=len(c),rejected=len(r),row=digest(row),tokens=digest([p,c,r]))
    return table


def verify(base):
    proof=read(OUT/'verification.json')
    active={t['id'] for f in ['sft_train.jsonl','dpo_v4_train.jsonl'] for t in rows(DATA/f)}
    original=rows4()
    pairs=OUT/'dpo_additions.jsonl'
    require(proof['active'] is False and proof['prospective']['sha256']==sha((DATA/'dpo_v4_train.jsonl').read_bytes()+pairs.read_bytes())
            and proof['scroll']==filehash(REPORT/'scroll.json') and proof['receipt']==filehash(DATA/RECEIPT)
            and proof['script']==filehash(HERE/'preferences6.py') and rows(pairs)==original
            and proof['sha256']==filehash(pairs) and proof['checks']==review(base)
            and len(proof['encoding'])==len(original)==4 and proof['screen']['corpus']['highest']<.8
            and proof['screen']['additional_max']<.8,'pair verification')
    for r in original:
        rec=proof['encoding'][r['id']]
        require(r['id'] not in active and rec['row']==digest(r) and
                0<rec['prompt']+max(rec['chosen'],rec['rejected'])<=20480,r['id'])


def publish(base):
    import dpo_train_v4 as trainer
    from tempfile import TemporaryDirectory
    checks=review(base)
    enc=encode(base)
    screen=separate()
    with TemporaryDirectory(dir=DATA.parent,prefix='.prospective-') as tmp:
        folder=Path(tmp)/'stage'
        folder.mkdir()
        dest=folder/'dpo_additions.jsonl'
        dest.write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows4()))
        check=trainer.validate_dpo_dataset(dest)
        require(check['num_pairs']==4 and check['bad_pairs']==0,'bad pair format')
        combined=Path(tmp)/'combined.jsonl'
        combined.write_bytes((DATA/'dpo_v4_train.jsonl').read_bytes()+dest.read_bytes())
        compat=trainer.validate_dpo_dataset(combined)
        require(compat['num_pairs']==1901 and compat['dry_run_ok'] is True,'combined validation')
        put(folder/'verification.json',dict(active=False,prospective=compat,scroll=filehash(REPORT/'scroll.json'),receipt=filehash(DATA/RECEIPT),sha256=filehash(dest),
            checks=checks,encoding=enc,screen=screen,script=filehash(HERE/'preferences6.py')))
        require(not OUT.exists(),'candidate already exists')
        folder.rename(OUT)
    verify(base)
    print('Verified',len(enc),'pairs, overlap',screen['corpus']['highest'],screen['additional_max'])


if __name__=='__main__' and sys.argv[2]=='publish':publish(Path(sys.argv[1]))
