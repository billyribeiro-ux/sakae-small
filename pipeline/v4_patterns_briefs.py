"""Keep integrations focused on their actual interfaces and regression evidence."""
import collections,json,re
from v4_patterns import F,tag,question,require,grams,targets,fence,digest
from v4_patterns_fragments import PRINTS,print_parts,studio,block

def concise(r,rec,q):
    kind=rec['kind']
    g=tag(r)
    if kind=='gallery' and rec['variant']=='integration':
        spec,frame=q.split(' Implement all marked sections')
        host=frame.split(F+'svelte\n')[1].split('<style>')[0]
        # Integration exercises only need the public model, local state, and insertion boundaries.
        listing='\n'.join(x.strip() for x in host.splitlines() if any(w in x for w in
           ('import ','⟦','function ','const ink','let p=','const clock','=$state','let faces','const points','viewBox','p=Math.')))
        spec+=(' Surface grid u from 0 to 2π and v from -1 to 1. Camera assigns yaw and pitch in radians for the built-in projector. '
               'Sorted faces expose corners, band, light and depth.' if rec['genre']=='mesh' else
               ' For each zero-based index draw returns center x,y, rotation in degrees and size as a tuple. Use clock.current for p.')
        return spec+' Fill the marked sections in these host excerpts. Return JSON keyed by slot.\n'+fence('svelte',listing.split('<style>')[0].strip())
    if kind=='gpu' and rec['variant']=='body':
        task=q.split('Group zero')[0]
        return task+' Return just the WGSL statements between the input and output shown.\n'+fence('wgsl',q[q.index('let v ='):].split('}')[0].strip())
    if kind!='fragment':return q
    spec,frame=q.split('\n'+F,1)
    spec=spec.removeprefix('Complete the marked slots in the existing file. ').replace('Return a fenced Svelte component. ','')
    spec=spec.replace('Write a complete GLSL ES 3.00 fragment shader for a motion identity. ','GLSL ES 3.00 motion identity. ')
    lang,code=block(F+frame)
    slots=rec['slots']
    spec=spec.split(' Return only the missing block')[0].split(' Return only a JSON object')[0]
    if lang=='rust':
        code=code.split('#[test]')[0].rstrip()
        if slots==['implementation']:
            return spec+' Reply with just the public function in a Rust fence. The host supplies the struct or export attributes.'
        if g in ('v4_http','dpo_http'):
            code=code[code.index('let valid='):].rstrip('}\n')
    if g in ('v4_print','dpo_print','refit_spatial_ui'):
        keep=[]
        for line in code.splitlines():
            if ('⟦' in line or 'from ' in line or 'viewBox' in line or 'let position' in line or
                'const playhead' in line or 'function seek' in line or 'let x =' in line):
                keep.append(line.strip())
        code='\n'.join(keep)
        spec+=' Svelte host excerpts below. The scene uses --paper, --accent and currentColor.'
    if g in ('v4_travel','dpo_travel','refit_svelte5_core'):
        code=code.split('<style>')[0].rstrip() if '⟦style⟧' not in code else code
    if g in ('dpo_gpu','v4_gpu'):
        spec=spec.split(' Group 0')[0]
        code=code[code.index('let v ='):].strip().rstrip('}\n')
    if g=='v4_shader':
        code=code[code.index('vec2 p='):].strip().rstrip('}\n')
        if slots==['field']:code=code.split('float aa=')[0].strip()
        spec+=' The distance field must declare float d, negative inside.'
    require(all(code.count('⟦'+s+'⟧')==1 for s in slots),r['id'])
    request='Fill only the missing block in a '+lang+' fence.' if len(slots)==1 else 'Fill the slots. Return JSON keyed by slot.'
    return spec+' '+request+'\n'+fence(lang,code)

def content(r):
    msg=next(m for m in r.get('prompt_messages',r.get('messages')) if m['role']=='user')
    if isinstance(msg['content'],str):return msg,'content'
    return next(p for p in msg['content'] if p['type']=='text'),'text'

def improve(rows,fresh,recipes,pool):
    for r in rows:
        rid=r['id']
        if rid not in fresh:continue
        msg,k=content(fresh[rid])
        msg[k]=concise(r,recipes[rid],msg[k])


    # Migrations: use an actual, different contract from this same training family.
    # No validation, benchmark, rejected or generated-outside-the-stack context.
    from v4_patterns import Tracker
    groups=collections.defaultdict(list)
    lookup={r['id']:r for r in rows}
    for rid,meta in sorted(recipes.items()):
        r=lookup[rid]
        family=meta['kind']
        if family=='fragment':
            g=tag(r)
            family={'dpo_service':'v4_rust','dpo_http':'v4_http','dpo_gpu':'v4_gpu',
                    'dpo_print':'v4_print','refit_spatial_ui':'v4_print','dpo_travel':'v4_travel',
                    'refit_kit_drizzle':'v4_kit','refit_drizzle_write':'v4_transaction','dpo_transaction':'v4_transaction',
                    'refit_rust_service_metrics':'v4_rust'}.get(g,g)
        if family=='gallery':family=meta['genre']
        if family=='mined':family+='_'+block(targets(r))[0]
        groups[family].append(rid)

    used=collections.Counter()
    from v4_patterns_art import catalog
    from itertools import islice
    scenes={g:list(islice(catalog(g=='mesh'),1+max(m['index'] for m in recipes.values() if m.get('genre')==g))) for g in ('mesh','graphic')}
    def alternatives(rid,meta,group):
        r=lookup[rid]
        m,k=content(fresh[rid])
        q=m[k]
        yield q
        if meta['kind']=='fragment':
            code=q.split(F)[-2] if F in q else ''
            g=tag(r)
            if g in ('v4_rust','dpo_service') and meta['slots']==['implementation']:
                contract=q.split('Compute the ')[1].split(' in input order.')[0]
                yield f'Rust fn only. Find the {contract} in arrival order. Signature pub fn report(events: &[Event]) -> Option<u128>. Widen u32 status, elapsed (ms), sent, received, attempt before arithmetic.'
            if g=='v4_wasm' and meta['slots']==['implementation']:
                name=q.split('Export ')[1].split(' ')[0]
                action=q.split('For consecutive pairs ')[1].split('. Clamp')[0]
                yield f'WASM renderer, pub fn {name}(input:&[f64])->Vec<f64>. On adjacent pairs {action}. Sanitize samples first (nonfinite to zero, saturate to [0,1]). Supply just this Rust function. Host handles the binding.'
            if g=='v4_wasm' and meta['slots']!=['implementation']:
                action=q.split('For consecutive pairs ')[1].split('. Clamp')[0]
                if meta['slots']==['transfer']:
                    yield f'In a Rust map closure, a and b are sanitized unit f64 samples. For each pair {action}. Supply the final statements yielding one f64.'
                else:
                    yield f'Implement only the Rust body. For overlapping pairs {action}. Input parameter input: &[f64]. Map nonfinite samples to zero, clamp to [0,1] and collect into Vec<f64>.'
            if g=='v4_shader':
                rule=q.split('Draw a ')[1].split('. Use vec2')[0]
                if meta['slots']==['field']:
                    yield f'GLSL ES. In main, warp aspect-correct vec2 p by float phase and define float d, negative inside. Shape and motion — {rule}. Return just these statements.'
                    yield f'Build the {rule}. The fragment stage supplies centered p and time phase. Its fwidth pass expects a signed distance d. Reply with the missing GLSL only.'
            if g in ('dpo_gpu','v4_gpu'):
                brief=q.split('Map clamped ')[1].split(' Fill')[0]
                if len(meta['slots'])==1:
                    yield 'WebGPU vertex transform. Given v:vec3f and x=clamp(w,0,1), declare t and point. Map clamped '+brief+' WGSL statements only.'
                elif meta['slots']==['easing','transform']:
                    yield 'WGSL. Map clamped '+brief+' Return JSON with easing (t expression in x) and transform (statements declaring point from vec3f v and t).'
            if g in ('dpo_http','v4_http'):
                yield 'Axum handler. '+q.split('Response. ')[1].split(' Fill')[0]+' Supply a JSON object for these placeholders.\n'+fence('rust',code[5:].strip())
            if g in ('v4_print','refit_spatial_ui','dpo_print'):
                instruction=q.split(' Svelte host excerpts')[0]
                parts=instruction.replace('Start at 25 percent. ','').split('Tween interrupted')
                symbols=', '.join(meta['slots'])
                host=q.split(F)[-2]
                hints=' '.join(line for line in host.splitlines() if 'import ' in line or 'viewBox=' in line)
                suffix=parts[1].split('Use ',1)[1] if len(parts)>1 else ''
                yield (parts[0]+'Use '+suffix+'\n'+hints+'\nSupply JSON code slots for '+symbols+
                       '. The host has position=25, playhead=new Tween(.25), seek(n) and x derived from playhead.current. '
                       'Use t for mapped progress. Respect reduced motion and restart from the visible state.')
        if meta['kind']=='context':
            source=PRINTS[rid[len('v4_replay_'):]]
            yield q+' Verify the behavior that previously broke. '+source['issue']
        if meta['kind']=='mined':
            lang,bad=block(r['rejected'].split('</think>')[-1].strip())
            a,b=meta['span']
            lines=bad.splitlines()
            for radius in (4,12,0):
                first=max(0,a-1-radius)
                last=min(len(lines),b+radius)
                if lang=='rust' and '#[cfg(test)]' in bad and last<bad.split('#[cfg(test)]')[0].count('\n'):
                    tests='\nExisting tests\n'+fence(lang,'#[cfg(test)]'+bad.split('#[cfg(test)]',1)[1])
                else:tests=''
                yield q.split(F)[0]+f'Excerpt of lines {first+1} to {last}\n'+fence(lang,'\n'.join(lines[first:last]))+tests
        if 'name' in meta:
            case=pool[meta['name']]
            def vector(i):
                return json.dumps(case['inputs'][i],ensure_ascii=False)+' → '+json.dumps(case['expected'][i],ensure_ascii=False)
            yield 'Regression examples (arguments → result)\n'+'\n'.join(map(vector,range(min(3,len(case['inputs'])))))+'\n'+q
        for ref in sorted(group,key=lambda x:used[x]):
            if ref==rid:continue
            sibling=recipes[ref]
            if sibling['kind']=='mined':continue
            if 'name' in sibling:
                c=pool[sibling['name']]
                sample=c['spec']+'\n'+fence('ts',c['good'])
            elif sibling['kind']=='fragment':
                other=lookup[ref]
                if sibling['source']==meta['source']:continue
                if tag(other)=='refit_spatial_ui':continue
                full=targets(other)
                if not full.startswith(F):continue
                sample=full
                if tag(other) in ('dpo_service','v4_rust','v4_wasm'):
                    raw=block(full)[1].split('#[test]')[0].rstrip()
                    sample=fence('rust',raw[raw.index('pub fn '):])
                if tag(other) in ('dpo_print','v4_print'):
                    study=PRINTS[ref.split('print_')[1]]
                    if study['prompt'].split(',')[0] in q:continue
                    parts=print_parts(study,study['good'])
                    sample=fence('svelte',parts['map']+'\n'+(parts.get('art') or parts['solid'])+'\n'+parts['control'])
                if tag(other) in ('v4_gpu','dpo_gpu','v4_shader'):
                    raw=block(full)[1]
                    sample=fence('glsl',raw.split('1.);\n',1)[1].split('float aa')[0].strip()) if tag(other)=='v4_shader' else fence('wgsl','let t ='+raw.split('let t =')[1].split('outputData')[0].strip())
            elif sibling['kind']=='gallery':
                _,src,_,_,_,_,_=scenes[sibling['genre']][sibling['index']]
                model=src.split('  function move')[1].split('</script>')[0]
                sample=fence('svelte','function move'+model.rstrip()+'\n'+src[src.index('<svg'):src.index('</svg>')+6])
            elif sibling['kind']=='context':
                sample=fence('svelte',PRINTS[ref[len('v4_replay_'):]]['good'])
            else:
                if sibling.get('variant') in ('body','integration'):continue
                sample=targets(fresh[ref])
            if len(sample)>6500 or len(sample)<60:continue
            used[ref]+=1
            yield ('Related implementation for comparison only. Its behavior belongs to another feature. '
                   'Use the conventions where applicable, leaving that code unchanged.\n'+sample+
                   '\nCurrent task and acceptance criteria\n'+q)
            used[ref]-=1

    tracker=Tracker()
    for family,group in groups.items():
        for rid in group:
            msg,k=content(fresh[rid])
            for choice in alternatives(rid,recipes[rid],group):
                msg[k]=choice
                sig=tracker.signature(question(fresh[rid]),syntax=False)
                if sig is not None:
                    tracker.add(sig)
                    break
            else:raise ValueError(('unresolved prompt',rid,family))

