"""Rendering, query and WASM contracts. No frozen evaluation answer is used here."""
import itertools, math
from v4_diversity import supervised, fence

FIELDS=[
 ('disk','length(p)-.49'),
 ('square','max(abs(p.x),abs(p.y))-.42'),
 ('capsule','length(p-vec2(clamp(p.x,-.35,.35),0.))-.25'),
 ('hollow diamond','abs(abs(p.x)+abs(p.y)-.6)-.075'),
 ('ring','abs(length(p)-.49)-.1'),
 ('diagonal stripe','abs(p.x-p.y*.6)-.19'),
 ('two disks','length(vec2(abs(p.x)-.32,p.y))-.26'),
 ('cross','min(max(abs(p.x)-.12,abs(p.y)-.57),max(abs(p.x)-.57,abs(p.y)-.12))'),
 ('crescent','max(length(p)-.6,.52-length(p-vec2(.24,.08)))'),
 ('lens','max(length(p+vec2(.26,0.)),length(p-vec2(.26,0.)))-.65'),
 ('wavy ribbon','abs(p.y-.19*sin(p.x*7.))-.11'),
 ('box frame','abs(max(abs(p.x),abs(p.y))-.44)-.055')]
WARPS=[
 ('ripple the horizontal axis','p.x += .15*sin(7.*p.y+phase);'),
 ('bend into a vertical parabola','p.y += .45*p.x*p.x*sin(phase);'),
 ('oscillate the aspect ratio while retaining area','float s=exp(.44*sin(phase)); p*=vec2(s,1./s);'),
 ('shear the grid','p.x += .5*p.y*cos(phase);'),
 ('follow an elliptical orbit','p-=vec2(.21*cos(phase),.13*sin(phase));'),
 ('displace along the radius','p*=1.+.21*sin(length(p)*8.-phase);'),
 ('repeat in horizontal cells','p=vec2(fract(p.x*1.5+.15*phase)*2.-1.,p.y);'),
 ('quantise onto a moving pixel grid','float n=12.+6.*cos(phase);p=floor(p*n+.5)/n;'),
 ('fold into mirrored columns','p.x=abs(p.x)-.44+.15*sin(phase);'),
 ('zoom logarithmically','p*=exp(.42*sin(phase));'),
 ('apply independent perpendicular waves','p+=.13*cos(p.yx*5.+vec2(phase,-phase));'),
 ('rotate the object and slide right','p.x-=.2*sin(phase);p=mat2(cos(phase),sin(phase),-sin(phase),cos(phase))*p;')]
def shaders():
    for i,((form,field),(motion,warp)) in enumerate(itertools.product(FIELDS,WARPS)):
        q=f'Write a complete GLSL ES 3.00 fragment shader for a motion identity. Draw a {form} on deep navy, then {motion}. Use vec2 resolution and float phase. Preserve aspect ratio, shade the interior in coral and gold and antialias with screen derivatives.'
        shader="""#version 300 es
precision highp float;
uniform vec2 resolution;
uniform float phase;
out vec4 fragColor;
void main() {
    vec2 p=(gl_FragCoord.xy*2.-resolution)/max(min(resolution.x,resolution.y),1.);
    WARP
    float d=FIELD;
    float aa=max(fwidth(d),.0001);
    float coverage=1.-smoothstep(-aa,aa,d);
    vec3 pigment=mix(vec3(.95,.22,.13),vec3(1.,.84,.38),clamp(.5+p.y*.78,0.,1.));
    fragColor=vec4(mix(vec3(.025,.065,.13),pigment,coverage),1.);
}""".replace('WARP',warp).replace('FIELD',field)
        yield supervised(f'v4_shader_{i}',q,fence('glsl',shader),'glsl_motion'),i%12>=10

FILTERS=[
 ('successful responses','lt(events.status, 300)','"status" <',300),
 ('server errors','gte(events.status, 500)','"status" >=',500),
 ('throttled requests','eq(events.status, 429)','"status" =',429),
 ('incomplete traces','isNull(events.finished)','"finished" is null',None),
 ('completed traces','isNotNull(events.finished)','"finished" is not null',None),
 ('records slower than 400ms','gt(events.elapsed, 400)','"elapsed" >',400),
 ('uncached requests','eq(events.cached, false)','"cached" =',False),
 ('cached requests','eq(events.cached, true)','"cached" =',True),
 ('client errors','between(events.status, 400, 499)','"status" between',400),
 ('nonempty downloads','gt(events.bytes, 0)','"bytes" >',0),
 ('empty downloads','eq(events.bytes, 0)','"bytes" =',0),
 ('redirects','between(events.status, 300, 399)','"status" between',300)]
SORTS=[
 ('fastest','asc(events.elapsed)','"elapsed" asc'),
 ('slowest','desc(events.elapsed)','"elapsed" desc'),
 ('newest','desc(events.created)','"created" desc'),
 ('oldest','asc(events.created)','"created" asc'),
 ('largest result','desc(events.bytes)','"bytes" desc'),
 ('smallest result','asc(events.bytes)','"bytes" asc'),
 ('highest status','desc(events.status)','"status" desc'),
 ('lowest status','asc(events.status)','"status" asc'),
 ('path in ascending order','asc(events.path)','"path" asc'),
 ('path in descending order','desc(events.path)','"path" desc'),
 ('most recent completed entry with incomplete entries last','sql`${events.finished} desc nulls last`','"finished" desc nulls last'),
 ('cached first','desc(events.cached)','"cached" desc')]
def routes():
    for i,((criterion,condition,where,parameter),(order,sort,ordering)) in enumerate(itertools.product(FILTERS,SORTS)):
        q=f'Implement a SvelteKit 3.7 TypeScript GET endpoint with Drizzle PostgreSQL. List {criterion}, {order} first, break ties with ascending id. Reject anonymous access with 401 and restrict results to locals.tenant. Accept a canonical limit of 1 through 80, default 20. Given db and events in ./connection, return only id and path. Status is an HTTP code from 200 to 599.'
        imports=', '.join(sorted({op for op in ['and','eq','lt','gte','gt','between','isNull','isNotNull','asc','desc','sql'] if op in ['and','eq','asc'] or op+'(' in condition or op+'(' in sort or sort.startswith(op+chr(96))}))
        code="""import { error, json } from '@sveltejs/kit';
import { IMPORTS } from 'drizzle-orm';
import { db, events } from './connection.ts';

export async function GET({locals,url}: {locals: {tenant?:string}, url:URL}) {
  if (!locals.tenant) error(401, 'Sign in');
  const raw=url.searchParams.get('limit') ?? '20';
  if (!/^[1-9][0-9]?$/.test(raw) || Number(raw)>80) error(400,'Invalid limit');
  const rows=await db.select({id:events.id,path:events.path}).from(events)
      .where(and(eq(events.tenant,locals.tenant),CONDITION))
      .orderBy(ORDER,asc(events.id))
      .limit(Number(raw));
  return json(rows);
}""".replace('IMPORTS',imports).replace('CONDITION',condition).replace('ORDER',sort)
        yield supervised(f'v4_kit_route_{i}',q,fence('ts',code),'kit_drizzle'),(i%12)>=10,(where,parameter,ordering)

WINDOWS=[
 ('use the larger neighbour','a.max(b)',max),('use the smaller neighbour','a.min(b)',min),
 ('average two neighbours','(a+b)*0.5',lambda a,b:(a+b)/2),
 ('measure the absolute difference','(a-b).abs()',lambda a,b:abs(a-b)),
 ('prefer the second sample with weight 75%','a*0.25+b*0.75',lambda a,b:a*.25+b*.75),
 ('accumulate only positive increments','(b-a).max(0.0)',lambda a,b:max(b-a,0)),
 ('use the geometric mean','(a*b).sqrt()',lambda a,b:math.sqrt(a*b)),
 ('use root mean square','((a*a+b*b)*0.5).sqrt()',lambda a,b:math.sqrt((a*a+b*b)/2)),
 ('combine as two independent coverages','a+b-a*b',lambda a,b:a+b-a*b),
 ('multiply opacity masks','a*b',lambda a,b:a*b)]
FINISH=[
 ('keep linear intensity','x',lambda x:x),
 ('smoothstep','x*x*(3.0-2.0*x)',lambda x:x*x*(3-2*x)),
 ('square-root transfer','x.sqrt()',math.sqrt),
 ('invert','1.0-x',lambda x:1-x),
 ('posterise to thirds','(3.0*x).round()/3.0',lambda x:math.floor(3*x+.5)/3),
 ('cosine ease','0.5-0.5*(x*std::f64::consts::PI).cos()',lambda x:.5-.5*math.cos(x*math.pi))]
def kernels():
    for i,((op,expr,step),(transfer,scale,transform)) in enumerate(itertools.product(WINDOWS,FINISH)):
        name=f'filter_{i}'
        q=f'Rust WASM for the rendering layer. Export {name} taking &[f64] to Vec<f64> via wasm_bindgen. For consecutive pairs {op}, then {transfer}. Clamp inputs to the unit interval, treat nonfinite values as zero and return an empty buffer when there are fewer than two samples. Include tests.'
        data=[0.,.25,.875,.5,1.,0.,0.]
        results=[float(transform(step(a,b))) for a,b in zip(data,data[1:])]
        code="""#![forbid(unsafe_code)]
use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn NAME(input: &[f64]) -> Vec<f64> {
    let unit = |v:f64| if v.is_finite() { v.clamp(0.0,1.0) } else { 0.0 };
    input.windows(2).map(|pair| {
        let (a,b) = (unit(pair[0]),unit(pair[1]));
        let x = EXPR;
        TRANSFER
    }).collect()
}
#[test]
fn boundaries() {
    assert!(NAME(&[0.5]).is_empty());
    let got=NAME(&[-1.0,0.25,0.875,0.5,1.2,f64::NAN,f64::INFINITY]);
    let expected=EXPECTED;
    assert_eq!(got.len(),expected.len());
    for (value,target) in got.iter().zip(expected) { assert!((value-target).abs()<1e-9); }
}""".replace('NAME',name).replace('EXPR',expr).replace('TRANSFER',scale).replace('EXPECTED',str(results))
        yield supervised(f'v4_wasm_filter_{i}',q,fence('rust',code),'wasm32_canon')

def rows():
    train,valid=[],[]
    for row,reserved,*_ in itertools.chain(shaders(),routes()):
        (valid if reserved else train).append(row)
    return train+list(kernels()),valid
