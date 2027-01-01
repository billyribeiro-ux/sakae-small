"""Render equivalent geometry with different sampling, caching and traversal strategies."""
from v4_patterns import require,WEB
import itertools, json, random, subprocess

ROTATIONS=[
'''const cy=Math.cos(yaw),sy=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch)''',
'''const basis=(angle:number)=>[Math.cos(angle),Math.sin(angle)]
    const [cy,sy]=basis(yaw),[cp,sp]=basis(pitch)''',
'''function basis(angle:number){
      return {cos:Math.cos(angle),sin:Math.sin(angle)}
    }
    const {cos:cy,sin:sy}=basis(yaw)
    const {cos:cp,sin:sp}=basis(pitch)''',
'''const [[cy,sy],[cp,sp]]=[yaw,pitch].map(r=>[Math.cos(r),Math.sin(r)])''']
DEPTH=[
'const depth=corners.reduce((sum,p)=>sum+p.depth,0)/4',
'''let depth=0
      for(const point of corners)depth+=point.depth/4''',
'''const [a,b,c,d]=corners
      const depth=(a.depth+b.depth+c.depth+d.depth)/4''']
TRAVERSAL=[
'''const grid=Array.from({length:33},(_,i)=>Array.from({length:17},(_,j)=>project(i,j)))
    return Array.from({length:512},(_,i)=>{
      const col=Math.floor(i/16),b=i%16
      const l=grid[col],r=grid[col+1]
      return face([l[b],l[b+1],r[b+1],r[b]],b)
    })''',
'''const vertices=Array.from({length:33*17},(_,k)=>project(Math.floor(k/17),k%17))
    const faces=[]
    for(let i=0;i<32;i++){
      for(let b=0;b<16;b++){
        const k=i*17+b
        faces.push(face([vertices[k],vertices[k+1],vertices[k+18],vertices[k+17]],b))
      }
    }
    return faces''',
'''const column=(i:number)=>Array.from({length:17},(_,j)=>project(i,j))
    const faces=[]
    let left=column(0)
    for(let i=1;i<=32;i++){
      const right=column(i)
      for(let b=0;b<16;b++){
        faces.push(face([left[b],left[b+1],right[b+1],right[b]],b))
      }
      left=right
    }
    return faces''',
'''function* strips(){
      let row=Array.from({length:17},(_,j)=>project(0,j))
      for(let col=1;col<=32;col++){
        const next=Array.from({length:17},(_,j)=>project(col,j))
        for(let j=0;j<16;j++)yield face([row[j],row[j+1],next[j+1],next[j]],j)
        row=next
      }
    }
    return Array.from(strips())''']
SAMPLE=[
    'const t=CURVE',
    'const time=(p:number)=>CURVE\n    const t=time(p)',
    'function response(p:number){return CURVE}\n    const t=response(p)',
    'const time=(p:number)=>{return CURVE}\n    const t=time(p)']
BATCH=[
    'let marks=$derived(Array.from({length:48},(_,i)=>draw(i,CLOCK)))',
    '''let marks=$derived.by(()=>{
    const items=[]
    for(let i=0;i<48;i++)items.push(draw(i,CLOCK))
    return items
  })''',
    '''function* sample(p:number){
    for(let i=0;i<48;i++)yield draw(i,p)
  }
  let marks=$derived(Array.from(sample(CLOCK)))''',
    '''const indices=Array.from({length:48},(_,i)=>i)
  let marks=$derived(indices.map(i=>draw(i,CLOCK)))''',
    '''function transforms(p:number){
    return Array.from({length:48},(_,i)=>draw(i,p))
  }
  let marks=$derived(transforms(CLOCK))''',
    '''let marks=$derived.by(()=>{
    const frame=new Array<number[]>(48)
    let i=frame.length
    while(i>0){i--;frame[i]=draw(i,CLOCK)}
    return frame
  })''']
def mesh(src,recipe):
    basis,depth,method=recipe
    angles=ROTATIONS[basis]
    for key,value in [('Math.cos(yaw)','cy'),('Math.sin(yaw)','sy'),('Math.cos(pitch)','cp'),('Math.sin(pitch)','sp')]:
        src=src.replace(key,value)
    src=src.replace('    function project(', '    '+angles+'\n    function project(')
    start=src.index('const grid=Array.from')
    end=src.index('\n  }',start)
    pipeline='''function face(corners:ReturnType<typeof project>[],band:number){
      '''+DEPTH[depth]+'''
      return {corners,band,depth,light:Math.min(1,Math.max(0,.5+depth/3))}
    }
    '''+TRAVERSAL[method]+'.sort((a,b)=>a.depth-b.depth)'
    return src[:start]+pipeline+src[end:],dict(basis=angles,tessellation=pipeline)

def flat(src,recipe,curve,draw,signal):
    response,method=recipe
    time=SAMPLE[response].replace('CURVE',curve)
    batch=BATCH[method].replace('CLOCK',signal)
    drawing=draw.replace('Array(48) as _,i','marks as mark,i').replace('$derived(draw(i,clock.current))','$derived(mark)')
    src=src.replace('const t='+curve,time).replace('</script>','  '+batch+'\n</script>')
    original=draw.replace('clock.current',signal)
    require(original in src,'missing drawing')
    return src.replace(original,drawing),dict(drawing=drawing,response=time,batch=batch)

def select(rows,styles):
    """Use the unchanged parser to allocate live rendering strategies."""
    from v4_arch import gate_search
    import v4_arch_scenes as scenes
    queue=list(scenes.material(rows))
    # Run the fixed parser once. Each line contains component text, never executable JS.
    driver=(WEB/'syntax-profiles.cjs').read_text().split('function template(')[0]
    driver=driver.replace("const input=JSON.parse(require('node:fs').readFileSync(0,'utf8'))",'')
    driver+="""
const keys=new Map()
require('node:readline').createInterface({input:process.stdin}).on('line',line=>{
 const code=JSON.parse(line)
 const ast=parse(code,{modern:true})
 const k=JSON.stringify(statements(ast.instance.content))
 if(!keys.has(k))keys.set(k,keys.size)
 console.log(keys.get(k))
})
"""
    lookup={r['id']:(i,r,m,c) for i,(r,m,c) in enumerate(queue)}
    used=set()
    with subprocess.Popen(['node','-e',driver],cwd=WEB,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def options(row):
            rid=row['id']
            i,r,m,c=lookup[rid]
            dims=(4,3,4) if m['genre']=='mesh' else (4,6)
            choices=list(itertools.product(*map(range,dims)))
            random.Random(5143+i).shuffle(choices)
            for item in choices:
                style=styles[rid][:3]+[list(item)]
                changed,(src,_,_)=scenes.design(r,m,c,style)
                print(json.dumps(src),file=proc.stdin,flush=True)
                k=int(proc.stdout.readline())
                if k in used:continue
                used.add(k)
                yield style,changed
                used.remove(k)
        out=gate_search([r for r,_,_ in queue],set(lookup),options)
        proc.stdin.close()
    require(len(used)==215 and all(out.values()),[k for k,v in out.items() if not v])
    return out

