"""Independent numerical witnesses for typed rendering, layout, motion and service code."""
import math, itertools, random, json
from v4_diversity import CURVES
from v4_patterns import require

# Tuple conventions are name, requested operation, TypeScript implementation, Python oracle.
# Camera, drawing and layout probes use non-square frames and reverse scrubs.
def mix(a,b,t):return a+(b-a)*t
def clamp(t): return min(1,max(0,t))

def compose(axes,seed):
    pool=list(itertools.product(*axes))
    random.Random(seed).shuffle(pool)
    yield from pool

TRAJECTORIES=[
 ('dolly','linear dolly from z to 1','x,y,z+(1-z)*t',lambda x,y,z,t:(x,y,mix(z,1,t))),
 ('swing','positive yaw through a quarter turn','x*Math.cos(t*Math.PI/2)+z*Math.sin(t*Math.PI/2),y,z*Math.cos(t*Math.PI/2)-x*Math.sin(t*Math.PI/2)',lambda x,y,z,t:(x*math.cos(t*math.pi/2)+z*math.sin(t*math.pi/2),y,z*math.cos(t*math.pi/2)-x*math.sin(t*math.pi/2))),
 ('cant','positive roll through 1 radian','x*Math.cos(t)-y*Math.sin(t),x*Math.sin(t)+y*Math.cos(t),z',lambda x,y,z,t:((complex(x,y)*complex(math.cos(t),math.sin(t))).real,(complex(x,y)*complex(math.cos(t),math.sin(t))).imag,z)),
 ('tilt','positive pitch through a half turn','x,y*Math.cos(t*Math.PI)-z*Math.sin(t*Math.PI),y*Math.sin(t*Math.PI)+z*Math.cos(t*Math.PI)',lambda x,y,z,t:(x,y*math.cos(math.pi*t)-z*math.sin(math.pi*t),y*math.sin(math.pi*t)+z*math.cos(math.pi*t))),
 ('breathe','inflate xy by a unit half-sine pulse while translating by -t along z','x*(1+Math.sin(t*Math.PI)),y*(1+Math.sin(t*Math.PI)),z-t',lambda x,y,z,t:(x*(1+math.sin(math.pi*t)),y*(1+math.sin(math.pi*t)),z-t)),
 ('spiral','add a growing one-turn xy orbit of radius t and rise along z by 2t','x+t*Math.cos(t*2*Math.PI),y+t*Math.sin(t*2*Math.PI),z+2*t',lambda x,y,z,t:(x+t*math.cos(math.tau*t),y+t*math.sin(math.tau*t),z+t*2)),
 ('billow','offset y by sin(3x + 6t) and z by cos(2y - 4t)','x,y+Math.sin(3*x+6*t),z+Math.cos(2*y-4*t)',lambda x,y,z,t:(x,y+math.sin(3*x+6*t),z+math.cos(2*y-4*t))),
 ('flatten','compress z by the square of remaining time, moving xy toward (1, -1)','x*(1-t)+t,y*(1-t)-t,z*(1-t)**2',lambda x,y,z,t:(mix(x,1,t),mix(y,-1,t),z*(1-t)**2)),
 ('vault','move by (t,4t(1-t),-2t)','x+t,y+4*t*(1-t),z-2*t',lambda x,y,z,t:(x+t,y+1-(2*t-1)**2,z-2*t)),
 ('skew','shear x by yt and y by -zt using original coordinates','x+y*t,y-z*t,z',lambda x,y,z,t:(x+t*y,y-t*z,z)),
 ('turn','quadratic Bézier from the input through (1,2,0) to (-1,0,1)','(1-t)**2*x+2*t*(1-t)-t*t,(1-t)**2*y+4*t*(1-t),(1-t)**2*z+t*t',lambda x,y,z,t:tuple(mix(mix(a,b,t),mix(b,c,t),t) for a,b,c in zip((x,y,z),(1,2,0),(-1,0,1)))),
 ('drift','translate by a damped spring along x, amplitude exp(-3t) times sin(8t), and descend by t squared','x+Math.exp(-3*t)*Math.sin(8*t),y-t*t,z',lambda x,y,z,t:(x+math.sin(8*t)/math.exp(3*t),y-t*t,z)),
 ('morph','blend the point toward its yzx permutation','x+(y-x)*t,y+(z-y)*t,z+(x-z)*t',lambda x,y,z,t:tuple(mix(a,b,t) for a,b in [(x,y),(y,z),(z,x)])),
 ('swell','offset z by a traveling radial wave sin(4r - 8t), r in xy','x,y,z+Math.sin(Math.hypot(x,y)*4-8*t)',lambda x,y,z,t:(x,y,z+math.sin(4*math.sqrt(x*x+y*y)-8*t))),
 ('extrude','extrude along the normalized vector (1,2,2) by t and double y at the end by linear scaling before extrusion','x+t/3,y*(1+t)+2*t/3,z+2*t/3',lambda x,y,z,t:(x+t/3,y+t*y+t*2/3,z+t*2/3)),
 ('contract','exponentially halve x, quarter y and double z over one interval','x*2**(-t),y*4**(-t),z*2**t',lambda x,y,z,t:(x/(2**t),y/(4**t),z*2**t))]
LENSES=[
 ('perspective','project to NDC with focal length 3, depth 7+c, positive y up','[3*a/(7+c),3*b/(7+c)]',lambda a,b,c:(3*a/(7+c),3*b/(7+c))),
 ('isometric','isometric u=(a-c)cos(30°), v=b-(a+c)/2','[(a-c)*Math.sqrt(3)/2,b-(a+c)/2]',lambda a,b,c:((a-c)*math.cos(math.pi/6),b-.5*(a+c))),
 ('polar','produce polar radius and azimuth around the y-axis in xz order','[Math.hypot(a,c),Math.atan2(c,a)]',lambda a,b,c:(math.dist((a,c),(0,0)),math.atan2(c,a))),
 ('shadow','land on y=0 along direction (1,-2,-1), return x and z','[a+b/2,c-b/2]',lambda a,b,c:(a+.5*b,c-.5*b)),
 ('skylight','return distance to (0,3,2) and unit-strength soft falloff 1/(1+d²)','[Math.hypot(a,b-3,c-2),1/(1+a*a+(b-3)**2+(c-2)**2)]',lambda a,b,c:(lambda d:(d,1/(1+d*d)))(math.dist((a,b,c),(0,3,2)))),
 ('sdf','signed distances to the radius 2 sphere and plane x+y+z=0 in that order','[Math.hypot(a,b,c)-2,(a+b+c)/Math.sqrt(3)]',lambda a,b,c:(math.sqrt(a*a+b*b+c*c)-2,sum((a,b,c))/math.sqrt(3))),
 ('fisheye','stereographic coordinates using depth 6+c, divide xy by depth plus vector length','[a,b].map(n=>n/(6+c+Math.hypot(a,b,6+c)))',lambda a,b,c:tuple(n/(6+c+math.sqrt(a*a+b*b+(6+c)**2)) for n in (a,b))),
 ('stereo','return left and right horizontal image coordinates, eyes at ±0.032, depth 8+c, focal length 2','[2*(a+.032)/(8+c),2*(a-.032)/(8+c)]',lambda a,b,c:tuple((a-offset)*2/(8+c) for offset in (-.032,.032))),
 ('haze','optical transmittance at density .25 and its complement, path length 6+c','[Math.exp(-.25*(6+c)),1-Math.exp(-.25*(6+c))]',lambda a,b,c:(lambda q:(q,1-q))(math.exp(-(6+c)/4))),
 ('ground','horizontal radius and distance from the diagonal ground line x=z','[Math.hypot(a,c),Math.abs(a-c)*Math.SQRT1_2]',lambda a,b,c:(math.sqrt(a*a+c*c),abs(a-c)/math.sqrt(2))),
 ('uv','orthographic UV from xy in [-2,2] with flipped vertical direction, allow overscan','[(a+2)/4,(2-b)/4]',lambda a,b,c:(.5+.25*a,.5-.25*b)),
 ('fade','soft clipping factor clamp((3-c)/4,0,1) and circle of confusion |c-1|/(6+c)','[Math.max(0,Math.min(1,(3-c)/4)),Math.abs(c-1)/(6+c)]',lambda a,b,c:(clamp((3-c)/4),abs(1-c)/(6+c)))]

def spatial():
    samples=[[-.75,.62,-.48,p] for p in (-.32,0,.24,.69,1,1.46,.35)]+[[1,-.5,.3,.41],[.26,.53,-1,.83]]
    for (name,move,expr,at),(view,lens,observe,measure),(timing,curve,clock) in compose((TRAJECTORIES,LENSES,CURVES),501):
        title=name+view.title()+timing.title().replace(' ','').replace('-','')
        sig='x:number,y:number,z:number,raw:number'
        good=('  const p=Math.min(1,Math.max(0,raw));\n'
              f'  const t={curve};\n  const [a,b,c]=[{expr}];\n  return {observe};')
        faults=[('Math.min(1,Math.max(0,raw))','Math.min(1,Math.abs(raw))','Negative seeks move the object off its start'),
                ('Math.min(1,Math.max(0,raw))','1-Math.min(1,Math.max(0,raw))','The timeline runs in reverse'),
                (f't={curve};',f't=({curve})*.5;','Only half the movement is available'),
                (f'[{expr}]',f'[{expr}].reverse()','World x and z are swapped')]
        spec=(f'Clamp finite scrub position raw to [0,1]. Use {timing} for t ({curve} with p clamped). '
              f'In right-handed object space with initial x,y,z in [-1,1], {move}. Call the result a,b,c. Then {lens}. Return two numbers in an array.')
        yield title,sig,spec,good,faults,samples,lambda x,y,z,p,clock=clock,at=at,measure=measure:measure(*at(x,y,z,clock(clamp(p))))

# CSS dimensions derived from the actual inset frame. The oracle uses physical edges.
FRAMES=[
 ('fit','contain 16:9 media','Math.min(w,h*16/9)','Math.min(h,w*9/16)',lambda w,h:(min(w,h*16/9),min(w*9/16,h))),
 ('cover','cover with a 4:3 image','Math.max(w,h*4/3)','Math.max(h,w*3/4)',lambda w,h:(max(w,h*4/3),max(w*.75,h))),
 ('split','take the wider golden-ratio pane at full height','w*2/(1+Math.sqrt(5))','h',lambda w,h:(w*(math.sqrt(5)-1)/2,h)),
 ('circle','inscribe a centered square','Math.min(w,h)','Math.min(w,h)',lambda w,h:(min(w,h),)*2),
 ('grid','size one of three equal columns with 16px gaps, height 40% of available height','(w-32)/3','.4*h',lambda w,h:((w-32)/3,h*2/5)),
 ('rail','reserve a drawer of min(35% width,300px) and a 48px toolbar','w-Math.min(.35*w,300)','h-48',lambda w,h:(max(.65*w,w-300),h-48)),
 ('strip','constrain width to 64rem at 16px and height to one fifth of width or available height','Math.min(1024,w)','Math.min(1024/5,w/5,h)',lambda w,h:(min(1024,w),min(h,min(w,1024)*.2))),
 ('portrait','contain a 3:5 portrait','Math.min(w,.6*h)','Math.min(h,w/.6)',lambda w,h:(min(w,.6*h),min(h,w*5/3))),
 ('spread','use two side-by-side leaves with a 24px gutter. Size one leaf in a 3:4 ratio contained in its half','Math.min(w/2-12,h*.75)','Math.min(h,(w-24)*2/3)',lambda w,h:(lambda x:(x,x*4/3))(min((w-24)/2,h*3/4))),
 ('stack','use two equal rows below a 52px bar with a 12px gap','w','(h-64)/2',lambda w,h:(w,h/2-32)),
 ('axis','use a full-width square clipped in height to half the available height','w','Math.min(w,h/2)',lambda w,h:(w,min(w,h/2))),
 ('thumb','choose a square of one sixth of the smaller dimension, at least 44px','Math.max(44,Math.min(w,h)/6)','Math.max(44,Math.min(w,h)/6)',lambda w,h:(max(44,min(w,h)/6),)*2)]
GUTTERS=[
 ('compact','16px left and right, 20px top and bottom','16','20',lambda x,y:(16,20)),
 ('fluid','3vw and 6vh per edge','width*.03','height*.06',lambda x,y:(x*3/100,y*6/100)),
 ('editorial','horizontal 5vw bounded to [12,64], vertical 32px','Math.min(64,Math.max(12,width*.05))','32',lambda x,y:(max(12,min(64,x/20)),32)),
 ('safe','8px plus 1vmin horizontally, 10vh vertically','8+Math.min(width,height)/100','height/10',lambda x,y:(8+min(x,y)*.01,y*.1)),
 ('wide','72px on landscape and 12px otherwise, vertical 24px','width>height?72:12','24',lambda x,y:(72 if x>y else 12,24)),
 ('inset','one twelfth of viewport width on each side and a 48px vertical margin on each end','width/12','48',lambda x,y:(x/12,48)),
 ('band','horizontal 24px and vertical min(56px, 8vw)','24','Math.min(56,width*.08)',lambda x,y:(24,min(56,x*8/100))),
 ('device','equal padding on all sides of 4vmin','Math.min(width,height)*.04','Math.min(width,height)*.04',lambda x,y:(min(x,y)*.04,)*2)]
ANCHORS=[
 ('center','center inside the viewport','[(width-a)/2,(height-b)/2]',lambda x,y,a,b,l,t:((x-a)*.5,(y-b)*.5)),
 ('end','dock to the available bottom right','[width-l-a,height-t-b]',lambda x,y,a,b,l,t:(x-l-a,y-t-b)),
 ('baseline','horizontally center along the available bottom edge','[(width-a)/2,height-t-b]',lambda x,y,a,b,l,t:((x-a)/2,y-t-b)),
 ('third','place at the first horizontal and second vertical thirds of remaining space','[l+(w-a)/3,t+2*(h-b)/3]',lambda x,y,a,b,l,t:(l+(x-2*l-a)/3,t+(y-2*t-b)*2/3)),
 ('snap','center and snap origin to integer pixels by flooring','[Math.floor((width-a)/2),Math.floor((height-b)/2)]',lambda x,y,a,b,l,t:(math.floor((x-a)/2+1e-8),math.floor((y-b)/2+1e-8))),
 ('optical','center horizontally, allocate 40% of remaining inner space above','[(width-a)/2,t+(h-b)*.4]',lambda x,y,a,b,l,t:((x-a)/2,t+.4*(y-2*t-b))),
 ('leading','align to the inner left edge and center vertically','[l,(height-b)/2]',lambda x,y,a,b,l,t:(l,(y-b)/2)),
 ('bounds','report bottom-right corner when centered','[(width+a)/2,(height+b)/2]',lambda x,y,a,b,l,t:((x+a)/2,(y+b)/2))]
def layouts():
    samples=[[320,731],[390,844],[740,343],[768,1024],[1024,768],[1251,801],[2048,1429],[643,643]]
    for (name,box,ax,by,size),(mode,desc,ll,tt,margin),(place,align,anchor,fn) in compose((FRAMES,GUTTERS,ANCHORS),124):
        title=mode+name.title()+place.title()
        spec=(f'For a viewport width and height of at least 320 CSS pixels each, apply symmetric insets ({desc}). In the remaining rectangle {box}. '
              f'Then {align}. Return [x,y] for this corner (top left unless specified) followed by the element width and height. Allow fractional pixels unless rounding is required.')
        body=(f'  const l={ll},t={tt};\n  const w=width-l*2,h=height-t*2;\n  const a={ax},b={by};\n'
              f'  return [...{anchor},a,b];')
        faults=[('width-l*2','width-l','The trailing inset is ignored'),('height-t*2','height-t','The bottom margin is not reserved'),
                (f'a={ax},',f'a=({ax})*2,','The box width is doubled'),(f'b={by};',f'b=({by})/2;','The box height is halved')]
        def oracle(x,y,margin=margin,size=size,fn=fn):
            l,t=margin(x,y)
            a,b=size(x-2*l,y-2*t)
            return (*fn(x,y,a,b,l,t),a,b)
        if place=='snap':continue # omit cross-runtime rounding boundaries
        yield title,'width:number,height:number',spec,body,faults[2:],samples,oracle

# Operations on a deployment feed. Disambiguate sorting, selection and projection.
FILTER=[
 ('canary','canary releases','e.canary',lambda e:e[4]),
 ('retry','failed jobs below retry limit 3','!e.ok && e.retry<3',lambda e:not e[1] and e[2]<3),
 ('prod','successful non-canary jobs','e.ok && !e.canary',lambda e:e[1] and not e[4]),
 ('slow','requests over 400 ms','e.ms>400',lambda e:e[3]>400),
 ('fresh','first attempts','e.retry===0',lambda e:e[2]==0),
 ('stuck','nonempty failed runs','!e.ok && e.ms!==0',lambda e:not e[1] and e[3]>0),
 ('stage','retries that recovered','e.retry>0 && e.ok',lambda e:e[2]>0 and e[1]),
 ('noisy','flaky canaries or jobs with at least three retries','(e.canary && !e.ok) || e.retry>=3',lambda e:(e[4] and not e[1]) or e[2]>=3),
 ('budget','within 400 ms inclusive and at most one retry','e.ms<=400 && e.retry<=1',lambda e:e[3]<=400 and e[2]<=1),
 ('check','first or last allowed attempt, retry count 0 or 3','[0,3].includes(e.retry)',lambda e:e[2] in (0,3)),
 ('batch','odd job IDs','e.id%2===1',lambda e:e[0]%2==1),
 ('incident','failed or over two seconds','!e.ok || e.ms>2000',lambda e:not e[1] or e[3]>2000)]
ORDER=[
 ('recent','take the last three in reverse sequence','.slice(-3).reverse()',lambda a:a[-3:][::-1]),
 ('every','retain alternate matches starting at index zero','.filter((_,i)=>i%2===0)',lambda a:a[::2]),
 ('sample','discard the first and last matches','.slice(1,-1)',lambda a:a[1:-1]),
 ('hot','sort slowest first and take four','.sort((a,b)=>b.ms-a.ms).slice(0,4)',lambda a:sorted(a,key=lambda x:-x[3])[:4]),
 ('quiet','sort by increasing retries then increasing duration','.sort((a,b)=>a.retry-b.retry || a.ms-b.ms)',lambda a:sorted(a,key=lambda x:(x[2],x[3]))),
 ('first','take through the first successful match inclusive, or all when none succeeded','.filter((_,i,all)=>!all.slice(0,i).some(j=>j.ok))',lambda a:a[:next((j+1 for j,x in enumerate(a) if x[1]),len(a))]),
 ('trim','omit the first match with the largest duration','.filter((_,i,all)=>i!==all.findIndex(v=>v.ms===Math.max(...all.map(q=>q.ms))))',lambda a:a[:a.index(max(a,key=lambda x:x[3]))]+a[a.index(max(a,key=lambda x:x[3]))+1:] if a else []),
 ('asc','sort ascending by id','.sort((a,b)=>a.id-b.id)',lambda a:sorted(a)),
 ('paired','keep an item if the previous match had a different outcome, excluding the first','.filter((v,i,a)=>i>0&&v.ok!==a[i-1].ok)',lambda a:[r for j,r in enumerate(a) if j and r[1]!=a[j-1][1]]),
 ('page','return entries three through six, one-based','.slice(2,6)',lambda a:a[2:6]),
 ('slowest','sort by descending retries then ascending id','.sort((a,b)=>b.retry-a.retry || a.id-b.id)',lambda a:sorted(a,key=lambda x:(-x[2],x[0])))]
FIELDS=[
 ('trace','id','j.id',lambda e:e[0]),
 ('attempt','one-based attempt count','j.retry+1',lambda e:e[2]+1),
 ('adjust','duration plus 250ms per retry','j.ms+250*j.retry',lambda e:e[3]+250*e[2]),
 ('flag','positive ID for success, negative otherwise','j.ok?j.id:-j.id',lambda e:e[0] if e[1] else -e[0]),
 ('excess','nonnegative excess over 400ms','Math.max(0,j.ms-400)',lambda e:max(0,e[3]-400)),
 ('rate','ceiling milliseconds per attempt','Math.ceil(j.ms/(j.retry+1))',lambda e:math.ceil(e[3]/(e[2]+1))),
 ('mark','two-bit flags with success in low bit and canary in high','Number(j.ok)+2*Number(j.canary)',lambda e:int(e[1])+int(e[4])*2),
 ('estimated','cost in 100 ms quanta, minimum one','Math.max(1,Math.ceil(j.ms/100))',lambda e:max(1,math.ceil(e[3]/100))),
 ('pause','capped exponential backoff in ms, 125 doubled per retry, cap 750','Math.min(750,125*2**j.retry)',lambda e:min(750,125*2**e[2])),
 ('delta','nonnegative remaining retry budget out of three','Math.max(0,3-j.retry)',lambda e:max(0,3-e[2])),
 ('lane','id modulo eight on canaries and modulo sixteen elsewhere','j.id%(j.canary?8:16)',lambda e:e[0]%(8 if e[4] else 16)),
 ('impact','duration on failures, zero otherwise','j.ok?0:j.ms',lambda e:0 if e[1] else e[3])]
JOB='{id:number,ok:boolean,retry:number,ms:number,canary:boolean}'
def jobs():
    rng=random.Random(516)
    samples=[[],[(1,True,1,400,False)]]
    for n in (7,16,20,30,32,37,49):
        samples.append([(i,rng.choice((True,False)),rng.randrange(5),rng.choice([0,20,399,400,401,1500,2310]),rng.random()<.48) for i in rng.sample(range(1,180),n)])
    for (f,desc,pred,select),(o,order,sequence,subset),(n,value,expr,take) in compose((FILTER,ORDER,FIELDS),321):
        body=f'  return runs.filter(e=>{pred})\n    {sequence}\n    .map(j=>{expr});'
        spec=(f'Process a page of at most 50 deployment records with unique positive integer ids, nonnegative integer retry counts and durations ms. '
              f'Select {desc}. Then {order}, preserving original order for ties. Return an array of {value} for those records. Preserve the input.')
        def to_tuple(e):return tuple(e[k] for k in ['id','ok','retry','ms','canary'])
        data=[[[dict(zip(('id','ok','retry','ms','canary'),s)) for s in a]] for a in samples]
        def oracle(a,select=select,subset=subset,take=take):return [take(e) for e in subset([to_tuple(j) for j in a if select(to_tuple(j))])]
        fault=(f'e=>{pred}',f'e=>!({pred})','The selector returns the complement of the requested cohort')
        yield f+o.title()+n.title(),'runs:readonly '+JOB+'[]',spec,body,[fault],data,oracle

def cases(kind):
    seen=set()
    for i,(name,sig,task,body,faults,inputs,fn) in enumerate(dict(spatial=spatial,layout=layouts,service=jobs)[kind]()):
        outputs=[[round(x,8) for x in fn(*v)] for v in inputs]
        vector=json.dumps(outputs)
        if vector in seen or len(set(map(str,outputs)))<3:continue
        seen.add(vector)
        header=f'export function {name}({sig}): number[] {{'
        before,bug,issue=faults[i%len(faults)]
        fault=body.replace(before,bug)
        require(body!=fault and body.count(before)==1,'Fault '+name)
        good=header+'\n'+body+'\n}'
        bad=header+'\n'+fault+'\n}'
        line=next(k for k,(a,b) in enumerate(zip(good.splitlines(),bad.splitlines())) if a!=b)
        yield dict(name=name,kind=kind,path='src/lib/'+name+'.ts',spec=task,header=header,good=good,bad=bad,line=line+1,
                   issue=issue,inputs=inputs,expected=outputs)

def inventory():
    import subprocess
    # Calibrate only authored modules, never run free text supplied by a training row.
    program="""
import {stripTypeScriptTypes} from 'node:module'
import fs from 'node:fs'
const data=JSON.parse(fs.readFileSync(0,'utf8'))
function compile(text) {
 const src=stripTypeScriptTypes(text.replace('export function','function'))
 return Function('return ('+src+')')()
}
const result={}
for (const c of data) {
 const valid=compile(c.good), faulty=compile(c.bad)
 const fails=(got,want)=>got.length!==want.length||want.some((v,i)=>!Number.isFinite(got[i])||Math.abs(v-got[i])>1e-6)
 let rejecting=[]
 for(const [i,args] of c.inputs.entries()) {
   if(fails(valid(...args),c.expected[i]))throw Error(c.name+' '+i+' '+valid(...args)+' '+c.expected[i])
   if(fails(faulty(...args),c.expected[i]))rejecting.push(i)
 }
 if(rejecting.length)result[c.name]=rejecting[0]
}
console.log(JSON.stringify(result))
"""
    result={}
    for group in ('spatial','layout','service'):
        pool=list(cases(group))
        subset=json.loads(subprocess.check_output(['node','--input-type=module','-e',program],input=json.dumps(pool),text=True))
        print(group,len(pool),'observable defects',len(subset),flush=True)
        require(not result.keys()&subset.keys(),'module collision')
        result.update(subset)
    return result

