"""Template extraction only at semantic boundaries. Reassemble byte-for-byte before acceptance."""
import json, re, difflib, itertools
from v4_patterns import F, targets, tag, text_only, question, require, answer, supervised, user, fence, digest
from v4_variety_repairs import call
import v4_studio as studio

PRINTS={r['key']:r for r in studio.studies()}

def pack(r,q,yes,no=None,pillar=None):
    rid=r['id']
    if 'chosen' in r:
        why='Check the requested invariants against the surrounding code. Preserve the public interface.'
        require(no and no!=yes,rid)
        return dict(id=rid,category=r['category'],prompt_messages=[user(q)],chosen=answer(yes,why),rejected=answer(no,why))
    row=supervised(rid,q,yes,pillar or r.get('pillar') or 'stack_repair')
    if r.get('images'):
        row['images']=r['images']
        row['messages'][0]['content']=[*[dict(type='image',image=k) for k in r['images']],dict(type='text',text=q)]
    return row

def block(s):
    a,b=s.strip().split('\n',1)
    require(a.startswith(F) and b.endswith('\n'+F),s[:60])
    return a[3:],b[:-4]

def mined(r):
    lang,good=block(targets(r))
    _,bad=block(r['rejected'].split('</think>')[-1].strip())
    q=question(r)
    require(bad in q,r['id'])
    a=bad.splitlines(True)
    b=good.splitlines(True)
    edges=[v for v in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes() if v[0]!='equal']
    _,i,_,j,_=edges[0]
    _,_,x,_,y=edges[-1]
    # Include enough scope to make the substitution unique, including local declarations.
    for reach in [2,5,9]:
        first=max(0,i-reach)
        end=min(len(a),x+reach)
        old=''.join(a[first:end])
        new=''.join(b[j-(i-first):y+(end-x)])
        if new and bad.count(old)==1 and bad.replace(old,new)==good:
            task=q.split(F)[0].split('Keep every test')[0].split('Return the complete')[0]
            q2=(task.split('. ')[0]+'. Repair the highlighted region only. Keep existing tests, the module API and all code outside lines '
                f'{first+1} through {end} unchanged. Reply with one {lang} block replacing these lines, including surrounding context inside this range.\n'+fence(lang,bad))
            def fmt(s):return F+lang+'\n'+s.rstrip('\n')+'\n'+F
            if bad.replace(old,new.rstrip('\n')+('\n' if old.endswith('\n') else ''))!=good:continue
            yield pack(r,q2,fmt(new),fmt(old)),dict(kind='mined',span=[first+1,end],source=digest(good),negative=digest(bad))

def print_parts(study,src):
    k=study['kind']
    ctrl=studio.CONTROLS[k][1]
    names={'control':ctrl}
    names['map']=re.search(r'let t = \$derived\(.*?\);',src)[0]
    names['seek']=src[src.index('function seek'):src.index('  let x =')].rstrip()
    if study['scene']<len(studio.PRINTS):
        names['art']=studio.PRINTS[study['scene']][-1]
    else:
        names['solid']=re.search(r'const shape = new [^;]+;',src)[0]
        names['projection']=src[src.index('const wire ='):src.index('</script>')].strip()
    names['readout']=next(l.strip() for l in src.splitlines() if 'Math.round(t*100)' in l)
    names['sizing']=next(l.strip() for l in src.splitlines() if 'max-height:58svh' in l)
    return names

def replay(r):
    key=r['id'][len('v4_replay_'):]
    study=PRINTS[key]
    src=study['good']
    fp=study['path']
    system=r['messages'][0]['content']
    require(system.count('--- '+fp+' ---\n'+study['bad'])==1,key)
    names=print_parts(study,src)
    alternatives=['control','art' if 'art' in names else 'solid','seek','readout','sizing']
    names['layout']=next(l.strip() for l in src.splitlines() if 'header,footer div' in l)
    alternatives.extend(['layout'])
    for step in range(1,5):
        for sub in itertools.combinations(alternatives,step):
            fields=['map',*sub]
            old=src
            edits=[]
            for field in fields:
                code=names[field]
                if not code or old.count(code)!=1:break
                marker='/* missing '+field+' */' if field in ('map','solid','seek','sizing','layout') else '<!-- missing '+field+' -->'
                old=old.replace(code,marker)
                edits.append(call(field,'edit',file_path=fp,old_string=marker,new_string=code)['tool_calls'][0])
            else:
                recovered=old
                for edit in edits:
                    args=edit['function']['arguments']
                    require(recovered.count(args['old_string'])==1,key)
                    recovered=recovered.replace(args['old_string'],args['new_string'])
                require(recovered==src,key)
                q=f'Restore the missing {", ".join(fields)} sections in {fp} from this brief. '+study['prompt']+' Use one exact edit per marked slot and leave all other files alone.'
                full=system.replace('--- '+fp+' ---\n'+study['bad'],'--- '+fp+' ---\n'+old)
                # Retain the 20K context. Never add filler or a model answer to the snapshot.
                if len(full)<len(system)-720:continue
                new=dict(r,mode='instruct',messages=[dict(role='system',content=full),user(q),dict(role='assistant',content='',tool_calls=edits)])
                yield new,dict(kind='context',slots=fields,source=digest(src))

def sections(g,a,b,parts):
    if g in ('dpo_print','v4_print','refit_spatial_ui'):
        p=print_parts(parts,a)
        has='art' if 'art' in p else 'solid'
        must=['map',has]
        extra=['control','sizing','seek','readout']
        if b:
            must+= [['seek'],['seek'],['seek'],['readout'],['sizing']][parts['fault']]
        for option in (['control'],[],['seek','control'],['readout','sizing'],['control','readout'],['sizing'],['seek'],extra):
            yield {k:p[k] for k in dict.fromkeys(must+option)}
    elif g in ('dpo_travel','v4_travel'):
        p={'progress':a[a.index('function paint'):a.index('  function go')].strip(),
           'driver':a[a.index('$effect('):a.index('</script>')].strip(),
           'scene':a[a.index('<svg'):a.index('</svg>')+6]}
        yield p
        yield {k:p[k] for k in ['progress','scene']}
    elif g=='refit_svelte5_core':
        yield {'animation':a[a.index('function move'):a.index('</script>')].strip(),'stage':a[a.index('<svg'):a.index('</svg>')+6],
               'interaction':a[a.index('<footer>'):a.index('</footer>')+9]}
        yield {'drawing':a[a.index('<svg'):a.index('</svg>')+6],'style':a[a.index('<style>'):] }
    elif g in ('dpo_gpu','v4_gpu'):
        yield dict(deform=a[a.index('let t ='):a.index('  outputData')].strip())
        yield dict(easing=a.split('let t = ')[1].split(';')[0],transform=a[a.index(';\n',a.index('let t ='))+2:a.index('  outputData')].strip())
        yield dict(easing=a.split('let t = ')[1].split(';')[0],position=a.split('let point = ')[1].split(';')[0])
        yield dict(clock=a[a.index('let t ='):a.index('let point =')].strip(),project=a[a.index('let point ='):a.index('  outputData')].strip())
    elif g in ('v4_http','dpo_http'):
        valid=a.split('.is_some_and(|v|')[1].split(');\n')[0]
        result=a.split('let result=')[1].split(';\n    (StatusCode')[0]
        p={'guard':valid,'body':result}
        for name,start,end in [('precondition','if !valid','\n    let Ok'),('decode','let Ok','\n    let result'),('reply','(StatusCode::OK','\n}')]:
            yield {**p,name:a[a.index(start):a.index(end,a.index(start))]}
        yield dict(header=a.split('let valid=')[1].split(';\n')[0],response=a[a.index('let result='):a.index('\n}')])
    elif g in ('v4_rust','dpo_service','refit_rust_service_metrics','refit_rust_path_geometry','v4_wasm','refit_wasm32_canon'):
        end=a.find('\n#[test]')
        code=a[:end if end>0 else len(a)].strip()
        yield dict(implementation=code[code.index('pub fn '):])
        yield dict(body=code[code.index('{\n',code.index('pub fn '))+2:code.rindex('}')].strip())
        if 'pub fn remap' in code:
            yield dict(body=code.split('let sample = ',1)[1].strip().rsplit('}',1)[0].strip())
        if '.filter(|e|' in code:
            yield dict(query=code[code.index('.filter('):code.rindex('}')].strip())
        if 'let x =' in code:yield dict(transfer=code[code.index('let x ='):code.index('\n    })',code.index('let x ='))])
    elif g in ('v4_shader','refit_glsl_motion'):
        body=a.split('void main() {')[1].split('\n}')[0]
        yield dict(field=body[body.index('\n',1):body.index('float ',body.index('float d=')+4)].strip())
        yield dict(shade=body[body.index('\n',1):].strip())
    elif g in ('dpo_transaction','refit_drizzle_write','v4_transaction'):
        start=a.index('.set(')
        end=a.index('\n      .returning') if '.returning' in a else len(a)
        yield dict(update=a[start:end])
        yield dict(values=a[start+5:a.index(')\n',start)],predicate=a[a.index('.where(')+7:end-1])
    elif g=='refit_kit_drizzle':
        yield dict(fields=a.split('select(')[1].split(').from')[0],conditions=a.split('.where(')[1].split(')\n')[0],ordering=a.split('.orderBy(')[1].split(')\n')[0])
        yield dict(query=a[a.index('.where'):a.index('.limit')].strip())
    elif g=='v4_kit':
        yield dict(query=a[a.index('db.select'):a.index('return json')].strip())

def fragments(r,source_id=None):
    g=tag(r)
    if g=='v4_replay':yield from replay(r);return
    if g=='dpo_mined':yield from mined(r);return
    is_pair='chosen' in r
    q=question(r) if is_pair else text_only(r)
    study=None
    if g in ('v4_print','dpo_print','refit_spatial_ui'):
        key=(source_id or r['id']).split('print_')[-1]
        study=PRINTS[key]
        lang='svelte'
        a=study['good']
        q=study['prompt']
        if is_pair: q+=' Prevent this regression. '+study['issue']
        if r.get('images'):q='Use the visual reference. '+q
    else:
        lang,a=block(targets(r))
    if is_pair:
        _,b=block(r['rejected'].split('</think>')[-1].strip())
        require(targets(r)==fence(lang,a),'wrong preferred '+r['id'])
    else:b=None
    q=q.replace('Include unit tests for empty and mixed input. ','').replace(' Include tests.','')
    for v,fields in enumerate(sections(g,a,b,study)):
        if any(not s or a.count(s)!=1 for s in fields.values()):continue
        slots={k:'⟦'+k+'⟧' for k in fields}
        frame=a
        for k,s in fields.items():frame=frame.replace(s,slots[k])
        if any(frame.count(s)!=1 for s in slots.values()):continue
        def reconstruct(d):
            out=frame
            for k,value in d.items():out=out.replace(slots[k],value)
            return out
        require(reconstruct(fields)==a,r['id'])
        negative=None
        if b:
            pattern=re.escape(frame)
            for k,s in slots.items():pattern=pattern.replace(re.escape(s),'(?P<'+k+'>.*?)')
            found=re.fullmatch(pattern,b,re.S)
            if not found:continue
            negative=found.groupdict()
            require(reconstruct(negative)==b,r['id'])
        def encode(chunks):
            if len(fields)==1:return fence(lang,next(iter(chunks.values())))
            return json.dumps(chunks,ensure_ascii=False)
        instruction=('Return only the missing block in a '+lang+' fence.' if len(fields)==1 else 'Return only a JSON object of code strings keyed by the marked slots.')
        message='Complete the marked slots in the existing file. '+q+' '+instruction+'\n'+fence(lang,frame)
        row=pack(r,message,encode(fields),encode(negative) if b else None)
        yield row,dict(kind='fragment',variant=v,source=digest(a),negative=digest(b) if b else None,slots=list(fields))

