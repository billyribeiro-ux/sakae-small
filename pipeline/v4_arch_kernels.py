"""Alternative implementations for the same executable V4 specifications."""

import v4_patterns_tasks as tasks
from v4_patterns import CERT, load, digest, require, question
from v4_patterns_kernels import cases

FAMILIES = {
    'service': ['pipeline','accumulator','generator','reverse-buffer','fold','flat-map','index-list','partition'],
    'spatial': ['vector','projector','camera-closure','object-frame','composed','affine-basis','axis-functions','homogeneous'],
    'layout': ['edges','local-frame','rectangles','alignment','corner-function','dimensions','nested-frame','measure-place'],
}

def feed(lines, style):
    selector, transform, mapping = [s.strip() for s in lines]
    pred = selector.split('filter(e=>',1)[1][:-1]
    value = mapping[len('.map(j=>'):-2]
    apply = transform.removeprefix('.')
    project = f'j=>{value}'
    item = '(typeof runs)[number]'
    if style == 1:
        return [f'const matches:{item}[]=[];',f'for(const e of runs) if({pred}) matches.push(e);',
                'const result:number[]=[];',f'for(const j of matches.{apply}) result.push({value});','return result;']
    if style == 2:
        return ['function* eligible(){',f'  for(const e of runs) if({pred}) yield e;', '}',
                f'return Array.from([...eligible()].{apply},{project});']
    if style == 3:
        return [f'const candidates:{item}[]=[];', 'for(let k=runs.length-1;k>=0;k--){','  const e=runs[k];',
                f'  if({pred}) candidates.push(e);','}',f'const page=candidates.reverse().{apply};',
                f'return Array.from(page,{project});']
    if style == 4:
        return [f'const picked=runs.reduce<{item}[]>((items,e)=>{{',f'  if({pred}) items.push(e);',
                '  return items;','},[]);',f'return picked.{apply}.map({project});']
    if style == 5:
        return [f'const source=runs.flatMap(e=>({pred})?[e]:[]);',f'const page=source.{apply};',
                'const out=new Array<number>(page.length);', 'for(let i=0;i<page.length;i++){',
                '  const j=page[i];',f'  out[i]={value};','}', 'return out;']
    if style == 6:
        return ['const indexes:number[]=[];', 'for(const [index,e] of runs.entries()){',
                f'  if({pred}) indexes.push(index);','}',
                f'return indexes.map(i=>runs[i]).{apply}.map({project});']
    return [f'const take=(e:{item})=>{pred};',
            f'const score=(j:{item})=>{value};',
            'const page=runs.slice();','let end=0;','for(const job of page){',
            '  if(take(job)) page[end++]=job;','}','page.length=end;',
            f'return page.{apply}.map(score);']

def space(lines, style):
    limit,clock,point,observe = [s.strip() for s in lines]
    pose=point.split(']=',1)[1][:-1]
    projection=observe[7:-1]
    ease=clock.split('=',1)[1][:-1]
    bound=limit.split('=',1)[1][:-1]
    if style==1:
        return ['function project(a:number,b:number,c:number){',f'  return {projection};','}',
                limit,clock,f'const point={pose};','return project(point[0],point[1],point[2]);']
    if style==2:
        return [f'const position=(t:number)=>{pose};',
                f'const frame=(p:number)=>position({ease});', f'const [a,b,c]=frame({bound});',observe]
    if style==3:
        return [limit,clock,point,'const world={a,b,c};','function screen({a,b,c}:typeof world){',
                '  '+observe,'}','return screen(world);']
    if style==4:
        return [f'const saturate=(raw:number)=>{bound};',f'const timing=(p:number)=>{ease};',
                f'const sample=(t:number)=>{pose};',f'const view=([a,b,c]:number[])=>{projection};',
                'return view(sample(timing(saturate(raw))));']
    if style==5:
        return [limit,clock,f'const world=Float64Array.from({pose});',
                'const a=world[0],b=world[1],c=world[2];',observe]
    if style==6:
        return [f'function move(x:number,y:number,z:number,t:number){{return {pose};}}',
                limit,clock,'const [a,b,c]=move(x,y,z,t);',observe]
    return [f'const pointAt=(t:number)=>Float64Array.of(...{pose},1);',
            limit,clock,'const [u,v,w,d]=pointAt(t);','const a=u/d,b=v/d,c=w/d;',observe]

def layout(lines,style):
    margins,bounds,box,result=[s.strip() for s in lines]
    anchor=result[len('return [...'):-len(',a,b];')]
    if style==1:
        return [margins,'const inner={left:l,top:t,right:width-l,bottom:height-t};',
                'const w=inner.right-l,h=inner.bottom-t;',box,result]
    if style==2:
        return [margins,bounds,box,f'const [x,y]={anchor};','const rect={x,y,width:a,height:b};','return [rect.x,rect.y,rect.width,rect.height];']
    if style==3:
        return [margins,'function position(a:number,b:number,w:number,h:number){','  '+result,'}',bounds,box,'return position(a,b,w,h);']
    if style==4:
        return [margins,bounds,box,f'const corner=()=>{anchor};','return corner().concat(a,b);']
    if style==5:
        return ['const axis=(v:number,gap:number)=>v-2*gap;',margins,
                'const [w,h]=[axis(width,l),axis(height,t)];',box,result]
    if style==6:
        return [margins,'function place(w:number,h:number){','  '+box,'  '+result,'}','return place(width-2*l,height-2*t);']
    return ['function measure(w:number,h:number){','  '+box,'  return {a,b};','}',
            margins,bounds,'const {a,b}=measure(w,h);',result]

def change(c,style):
    if isinstance(style,list):
        from v4_strategies import change as composite
        return composite(c,style)
    if not style:return c
    def convert(code):
        lines=code.splitlines()
        body={'spatial':space,'service':feed,'layout':layout}[c['kind']](lines[1:-1],style)
        return '\n'.join([lines[0],*['  '+s for s in body],lines[-1]])
    good,bad=map(convert,(c['good'],c['bad']))
    line=next(i for i,(a,b) in enumerate(zip(good.splitlines(),bad.splitlines())) if a!=b)
    return dict(c,good=good,bad=bad,line=line+1)

def substitute(r,c,x,recipe):
    if c==x:return r
    if recipe['mode']=='review':
        new,proof=tasks.module(r,x,recipe['witness'],recipe['variant'],'review')
        require(proof==recipe,'review variant')
        # Keep any additional checked regression inputs in front of the review.
        old=question(r)
        prefix=old[:old.index('Review `')]
        prompt=new.get('messages') or new['prompt_messages']
        prompt[1]['content']=prefix+prompt[1]['content']
        return new
    def stuck(o):return o['good'].replace(o['header'],o['header']+'\n  raw=0;')
    pairs=[(c['good'],x['good']),(c['bad'],x['bad']),(stuck(c),stuck(x))]
    def update(v):
        if isinstance(v,dict):return {k:update(s) for k,s in v.items()}
        if isinstance(v,list):return [update(s) for s in v]
        if not isinstance(v,str):return v
        for before,after in pairs:
            v=v.replace(before,after)
        return v
    return update(r)

def catalog():
    return {c['name']:c for family in FAMILIES for c in cases(family)}

def recipes():
    return {'pattern_'+digest(k)[:20]:m for k,m in load(CERT)['recipes'].items() if 'name' in m}

def choose(rid,round_no=0):
    return (int(digest(rid)[:6],16)+round_no)%8

def build(rows,overrides):
    book=recipes()
    pool=catalog()
    patched={}
    entries=[]
    for r in rows:
        rid=r['id']
        if rid not in book:continue
        m=book[rid]
        c=pool[m['name']]
        style=overrides.get(rid,choose(rid))
        x=change(c,style)
        new=substitute(r,c,x,m)
        if style:require(new!=r,('missing replacement',rid,m['name']))
        patched[rid]=new
        entries.append((x,m))
    return patched,entries

