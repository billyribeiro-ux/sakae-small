"""Compositions of typed operations for existing service, motion and layout tasks.

Every operation consumes a real intermediate value. No conditional on the task ID
or sample inputs appears in the generated modules. Mutants use the same code path.
"""
import itertools, json, random, subprocess, re
from v4_patterns import require, WEB, digest
from v4_patterns_kernels import ORDER, spatial, layouts, jobs

DIMENSIONS={'service':(4,11,5,10),'spatial':(5,5,9,7),'layout':(5,5,5,6)}

def service(lines,choice):
    rule,collect,order,emit=choice
    cond=lines[0][len('return runs.filter(e=>'):-1]
    sequence=lines[1]
    value=lines[2][len('.map(j=>'):-2]
    require(any(sequence==entry[2] for entry in ORDER),'bad order')
    # Keep omission stable, even for ties. Do the expensive searches once per page.
    item='(typeof runs)[number]'
    start=[
        '',
        f'const eligible=(e:{item})=>{cond};',
        f'function eligible(e:{item}){{\n  return {cond};\n}}',
        f'function eligible(e:{item}){{\n  if({cond}) return true;\n  return false;\n}}'
    ][rule]
    pred='eligible(e)' if rule else cond
    keep='eligible' if rule else 'e=>'+cond
    buf='const selected:'+item+'[]=[];'
    take=[
        f'const selected=runs.filter({keep});',
        f'''{buf}
for(const e of runs) if({pred}) selected.push(e);''',
        f'''function* matching(){{
  for(const e of runs) if({pred}) yield e;
}}
const selected=Array.from(matching());''',
        f'''{buf}
for(let i=0;i<runs.length;i++){{
  const e=runs[i];
  if(!({pred})) continue;
  selected.push(e);
}}''',
        f'''const selected=runs.reduce<{item}[]>((out,e)=>{{
  if({pred}) out.push(e);
  return out;
}},[]);''',
        f'''const selected=runs.slice();
let size=0;
for(const e of selected){{
  if({pred}) selected[size++]=e;
}}
selected.length=size;''',
        f'''const indices:number[]=[];
for(const [i,e] of runs.entries()){{
  if({pred}) indices.push(i);
}}
const selected=indices.map(i=>runs[i]);''',
        f'''{buf}
let index=0;
while(index<runs.length){{
  const e=runs[index++];
  if({pred}) selected.push(e);
}}''',
        f'''{buf}
runs.forEach(e=>{{
  if({pred}) selected.push(e);
}});''',
        f'''function select(input:typeof runs){{
  const out:{item}[]=[];
  for(const e of input){{
    if({pred}) out.push(e);
  }}
  return out;
}}
const selected=select(runs);''',
        f'''function* matching(){{
  for(let index=0;index<runs.length;index++){{
    const e=runs[index];
    if(!({pred})) continue;
    yield e;
  }}
}}
const selected=[...matching()];'''
    ][collect]
    page=[
        f'const page=selected{sequence};',
        f'function windowOf(items:{item}[]){{return items{sequence};}}\nconst page=windowOf(selected);',
        f'const windowOf=(items:{item}[])=>items{sequence};\nconst page=windowOf(selected);',
        f'if(!selected.length)return [];\nconst page=selected{sequence};',
        f'''function windowOf(items:{item}[]){{
  if(items.length===0)return [];
  return items{sequence};
}}
const page=windowOf(selected);'''
    ][order]
    if sequence==ORDER[6][2]:
        take+='\nconst peak=selected.reduce((ms,j)=>Math.max(ms,j.ms),-1);\nconst skip=selected.findIndex(j=>j.ms===peak);'
        page=page.replace(sequence,'.filter((_,i)=>i!==skip)')
    if sequence==ORDER[5][2]:
        take+='\nconst stop=selected.findIndex(job=>job.ok);'
        page=page.replace(sequence,'.slice(0,stop<0?selected.length:stop+1)')
    project=[
        f'return page.map(j=>{value});',
        f'''const values:number[]=[];
for(const j of page) values.push({value});
return values;''',
        f'''const values=new Array<number>(page.length);
for(let i=0;i<page.length;i++){{
  const j=page[i];
  values[i]={value};
}}
return values;''',
        f'''function* project(){{
  for(const j of page) yield {value};
}}
return Array.from(project());''',
        f'''const project=(j:{item})=>{value};
return Array.from(page,project);''',
        f'''function project(j:{item}){{return {value};}}
return page.map(project);''',
        f'''const values:number[]=[];
let cursor=0;
while(cursor<page.length){{
  const j=page[cursor++];
  values.push({value});
}}
return values;''',
        f'''const values:number[]=[];
page.forEach(j=>values.push({value}));
return values;''',
        f'''const values=new Array<number>(page.length);
for(const [i,j] of page.entries()){{
  values[i]={value};
}}
return values;''',
        f'''function score(j:{item}){{return {value};}}
const result:number[]=[];
for(const job of page) result.push(score(job));
return result;'''
    ][emit]
    return [start,take,page,project]

def motion(lines,choice):
    clamp,timing,move,view=choice
    bound,curve,point,observe=lines
    limit=bound.split('=',1)[1][:-1]
    ease=curve.split('=',1)[1][:-1]
    pose=point.split(']=',1)[1][:-1]
    projection=observe[len('return '):-1]
    raw='Math.abs(raw)' if 'Math.abs' in limit else 'raw'
    end='1-fraction' if limit.startswith('1-') else 'fraction'
    range_step=[
        bound,
        f'const clamp=(raw:number)=>{limit};\nconst p=clamp(raw);',
        f'function progress(raw:number){{return {limit};}}\nconst p=progress(raw);',
        f'const offset={raw};\nconst fraction=offset<0?0:offset>1?1:offset;\nconst p={end};',
        f'function bounded(n:number){{\n  if(n<0)return 0;\n  if(n>1)return 1;\n  return n;\n}}\nconst fraction=bounded({raw});\nconst p={end};',
    ][clamp]
    time_step=[
        curve,
        f'function easing(p:number){{return {ease};}}\nconst t=easing(p);',
        f'const easing=(p:number)=>{ease};\nconst t=easing(p);',
        f'const clock=(p:number)=>{{\n  if(p===0)return 0;\n  return {ease};\n}};\nconst t=clock(p);',
        f'function timing(p:number){{return {{time:{ease}}};}}\nconst {{time:t}}=timing(p);'
    ][timing]
    world=[
        point,
        f'function position(t:number){{return {pose};}}\nconst [a,b,c]=position(t);',
        f'const position=(t:number)=>{pose};\nconst [a,b,c]=position(t);',
        f'''const world=Float64Array.from({pose});
const a=world[0],b=world[1],c=world[2];''',
        f'''function transform(x:number,y:number,z:number,t:number){{
  const [u,v,w]={pose};
  return {{a:u,b:v,c:w}};
}}
const {{a,b,c}}=transform(x,y,z,t);''',
        f'''function transform(t:number){{
  const [a,b,c]={pose};
  return {{a,b,c}};
}}
const {{a,b,c}}=transform(t);''',
        f'''const trajectory=(t:number)=>{{
  const [a,b,c]={pose};
  return {{a,b,c}};
}};
const {{a,b,c}}=trajectory(t);''',
        f'''function worldAt(t:number){{
  return Float64Array.from({pose});
}}
const world=worldAt(t);
const a=world[0],b=world[1],c=world[2];''',
        f'''const position=(t:number)=>{pose};
const world=position(t);
const a=world[0],b=world[1],c=world[2];'''
    ][move]
    image=[
        observe,
        f'function project(a:number,b:number,c:number){{return {projection};}}\nreturn project(a,b,c);',
        f'const measure=([a,b,c]:number[])=>{projection};\nreturn measure([a,b,c]);',
        f'const [horizontal,vertical]={projection};\nreturn [horizontal,vertical];',
        f'''function evaluate(){{
  const [u,v]={projection};
  return {{u,v}};
}}
const {{u,v}}=evaluate();
return [u,v];''',
        f'''const project=(a:number,b:number,c:number)=>{{
  const [u,v]={projection};
  return {{u,v}};
}};
const pixel=project(a,b,c);
return [pixel.u,pixel.v];''',
        f'''const scene={{a,b,c}};
function measure({{a,b,c}}:typeof scene){{return {projection};}}
return measure(scene);'''
    ][view]
    return [range_step,time_step,world,image]


def layout(lines,choice):
    edge,space,fit,align=choice
    margins,area,box,output=lines
    anchor=output[len('return [...'):-len(',a,b];')]
    left,top=margins[len('const l='):-1].split(',t=')
    ax,by=box[len('const a='):-1].split(',b=')
    return [[
        margins,
        f'const insets={{left:{left},top:{top}}};\nconst {{left:l,top:t}}=insets;',
        f'function insets(width:number,height:number){{return [{left},{top}];}}\nconst [l,t]=insets(width,height);',
        f'const insets=(width:number,height:number)=>[ {left}, {top} ];\nconst [l,t]=insets(width,height);',
        f'''function padding(){{
  {margins}
  return {{l,t}};
}}
const {{l,t}}=padding();'''
    ][edge],[
        area,
        'const inner={right:width-l,bottom:height-t};\nconst w=inner.right-l,h=inner.bottom-t;',
        'const interior=(length:number,gap:number)=>length-2*gap;\nconst w=interior(width,l),h=interior(height,t);',
        'function content(length:number,gap:number){return length-gap*2;}\nconst [w,h]=[content(width,l),content(height,t)];',
        'function bounds(){\n  const w=width-l*2,h=height-t*2;\n  return {w,h};\n}\nconst {w,h}=bounds();'
    ][space],[
        box,
        f'function size(w:number,h:number){{return [{ax},{by}];}}\nconst [a,b]=size(w,h);',
        f'const size=(w:number,h:number)=>({{a:{ax},b:{by}}});\nconst {{a,b}}=size(w,h);',
        f'''function measure(){{
  {box}
  return {{a,b}};
}}
const {{a,b}}=measure();''',
        f'''const extent={{width:{ax},height:{by}}};
const {{width:a,height:b}}=extent;'''
    ][fit],[
        output,
        f'function place(a:number,b:number){{return {anchor};}}\nreturn [...place(a,b),a,b];',
        f'const origin=()=>{anchor};\nreturn origin().concat(a,b);',
        f'const [x,y]={anchor};\nreturn [x,y,a,b];',
        f'''function place(){{
  const [x,y]={anchor};
  return {{x,y,width:a,height:b}};
}}
const rect=place();
return [rect.x,rect.y,rect.width,rect.height];''',
        f'''const frame=(a:number,b:number)=>{{
  const [x,y]={anchor};
  return [x,y,a,b];
}};
return frame(a,b);'''
    ][align]]

def change(case,choice):
    generate={'layout':layout,'spatial':motion,'service':service}[case['kind']]
    def build(body):
        parts=generate([line.strip() for line in body.splitlines()[1:-1]],choice)
        lines=['  '+line for part in parts for line in part.splitlines()]
        return '\n'.join([case['header'],*lines,'}'])
    good,bad=map(build,[case['good'],case['bad']])
    line,=[i+1 for i,(g,b) in enumerate(zip(good.splitlines(),bad.splitlines(),strict=True)) if g!=b]
    return dict(case,good=good,bad=bad,line=line)

def candidates():
    """Index candidate combinations using the same statement parser as the baseline."""
    from v4_patterns_kernels import cases
    all_styles=[]
    scripts=[]
    for family,dims in DIMENSIONS.items():
        sample=next(cases(family))
        for choice in itertools.product(*map(range,dims)):
            all_styles.append((family,list(choice)))
            scripts.append(change(sample,choice)['good'])
    # Only the fixed local parser is evaluated as JS. Modules are passed as data to parse().
    driver=(WEB/'syntax-profiles.cjs').read_text().split('function template(')[0]+"""
const keys=input.map(s=>JSON.stringify(statements(parse('<script lang="ts">'+s+'</script>',{modern:true}).instance.content)))
const index=new Map()
process.stdout.write(JSON.stringify(keys.map(k=>{if(!index.has(k))index.set(k,index.size);return index.get(k)})))
"""
    result=subprocess.run(['node','-e',driver],cwd=WEB,text=True,input=json.dumps(scripts),capture_output=True)
    if result.returncode:raise RuntimeError(result.stderr[-1400:])
    buckets={kind:{} for kind in DIMENSIONS}
    for (family,style),key in zip(all_styles,json.loads(result.stdout),strict=True):
        buckets[family].setdefault(key,style)
    return buckets

def choose(rows):
    from v4_arch import gate_search
    import v4_arch_kernels as kernels
    recipes=kernels.recipes()
    pool=kernels.catalog()
    buckets=candidates()
    print('candidate structures',{k:len(b) for k,b in buckets.items()},flush=True)
    used=set()
    def options(row):
        rid=row['id']
        recipe=recipes[rid]
        case=pool[recipe['name']]
        options=list(buckets[case['kind']].items())
        random.Random(digest(rid)).shuffle(options)
        for key,choice in options:
            if key in used or not any(choice):continue
            changed=change(case,choice)
            # The choice is reserved when the generator is closed on an accepted row.
            used.add(key)
            yield choice,kernels.substitute(row,case,changed,recipe)
            used.remove(key)
    book=gate_search([r for r in rows if r['id'] in recipes],set(recipes),options)
    require(len(used)==len(book)==1440 and all(book.values()),'insufficient profile coverage')
    return book

def extra(entries):
    """Calculate additional boundary and randomized vectors using the independent Python oracles."""
    import math
    pool={c['name']:c for c,_ in entries}
    rng=random.Random(643)
    more={}
    for family in (layouts,spatial,jobs):
        for name,_,_,_,_,_,fn in family():
            if name not in pool:continue
            if family==jobs:
                args=[[[dict(id=j,ok=bool(rng.getrandbits(1)),retry=rng.randrange(8),
                             ms=rng.choice([0,399,400,401,2000,2001,rng.randrange(3000)]),
                             canary=bool(rng.getrandbits(1))) for j in rng.sample(range(1,200),n)]]
                      for n in [0,1,2,3,4,5,6,7,49,50]+[rng.randrange(51) for _ in range(10)]]
            elif family==spatial:
                args=[[*(rng.uniform(-1,1) for _ in range(3)),v] for v in [-1,-.001,0,.001,.25,.5,.999,1,1.001,2]+[rng.random() for _ in range(10)]]
            else:
                args=[[320,320],[321,320],[320,321],[4096,320],[320,4096],[768,768],[1024,1024],[1280,800]]+[[rng.uniform(320,2200),rng.uniform(320,1500)] for _ in range(12)]
            expected=[fn(*x) for x in args]
            require(all(math.isfinite(y) for v in expected for y in v),name)
            c=pool[name]
            more[name]=dict(c,inputs=c['inputs']+args,expected=c['expected']+expected)
    return [(more[c['name']],recipe) for c,recipe in entries]

