"""Independent oracle inputs for stack-specific executable preferences."""
import itertools,math,json
from v4_diversity import supervised,user,answer,fence

def pack(category,lang,key,brief,preferred,negative,why,stage):
    if stage=='sft':
        return supervised('v4_'+key,brief,fence(lang,preferred),category)
    return dict(id='dpo_'+key,category=category,prompt_messages=[user(brief)],
        chosen=answer(fence(lang,preferred),why),rejected=answer(fence(lang,negative),why))

TIMELINES=[
 ('linear playhead','x',lambda x:x),
 ('ease in with a square law','x*x',lambda x:x*x),
 ('quadratic deceleration','x*(2.-x)',lambda x:1-(1-x)**2),
 ('smoothstep interpolation','smoothstep(0.,1.,x)',lambda x:x*x*(3-2*x)),
 ('triangle wave with the peak at halfway','1.-abs(2.*x-1.)',lambda x:2*min(x,1-x)),
 ('sine wave from zero through one and back','sin(x*3.14159265)',lambda x:math.sin(x*math.pi)),
 ('cubic acceleration','x*x*x',lambda x:x**3),
 ('cosine interpolation with resting endpoints','.5-.5*cos(x*3.14159265)',lambda x:(1-math.cos(x*math.pi))/2),
 ('four held steps including the final endpoint','floor(x*4.)*.25',lambda x:int(4*x)/4),
 ('delay until the midpoint, then linear','max(0.,2.*x-1.)',lambda x:max(0,2*x-1)),
 ('complete in the first third','min(1.,3.*x)',lambda x:min(1,3*x)),
 ('parabolic jump with peak height one','4.*x*(1.-x)',lambda x:4*x-4*x*x),
 ('smooth transition only over the middle half','smoothstep(.25,.75,x)',lambda x:(lambda u:u*u*(3-2*u))(min(1,max(0,2*x-.5)))),
 ('linear rewind','1.-x',lambda x:1-x),
 ('quadratic rewind','(1.-x)*(1.-x)',lambda x:(1-x)**2),
 ('square root ease out','sqrt(x)',math.sqrt)]
TRANSFORMS=[
 ('yaw about Y by t radians','vec3f(c*v.x+s*v.z,v.y,c*v.z-s*v.x)',lambda x,y,z,t:(x*math.cos(t)+z*math.sin(t),y,z*math.cos(t)-x*math.sin(t))),
 ('pitch about X by t radians','vec3f(v.x,c*v.y-s*v.z,s*v.y+c*v.z)',lambda x,y,z,t:(x,y*math.cos(t)-z*math.sin(t),y*math.sin(t)+z*math.cos(t))),
 ('rotate the plane counterclockwise by t radians','vec3f(c*v.x-s*v.y,s*v.x+c*v.y,v.z)',lambda x,y,z,t:(x*math.cos(t)-y*math.sin(t),x*math.sin(t)+y*math.cos(t),z)),
 ('separate depth layers by t in the sign of z','v+vec3f(0.,0.,sign(v.z)*t)',lambda x,y,z,t:(x,y,z+((z>0)-(z<0))*t)),
 ('shear x by t times y','vec3f(v.x+t*v.y,v.yz)',lambda x,y,z,t:(x+t*y,y,z)),
 ('apply a 2D dolly at focal length 3 with divisor 3+z+t, preserve depth','vec3f(v.xy*3./(3.+v.z+t),v.z)',lambda x,y,z,t:(x*3/(3+z+t),y*3/(3+z+t),z)),
 ('interpolate to a reflection across the floor y=0','mix(v,vec3f(v.x,-v.y,v.z),t)',lambda x,y,z,t:(x,y*(1-2*t),z)),
 ('bend the surface in z by t times squared planar radius','vec3f(v.xy,v.z+t*dot(v.xy,v.xy))',lambda x,y,z,t:(x,y,z+t*(x*x+y*y))),
 ('scale x by 1+t, inversely scale y, retain z','v*vec3f(1.+t,1./(1.+t),1.)',lambda x,y,z,t:(x*(1+t),y/(1+t),z)),
 ('expand all axes about the pivot (1,0,0) by factor 1+t','v+(v-vec3f(1.,0.,0.))*t',lambda x,y,z,t:(x+(x-1)*t,y*(1+t),z*(1+t))),
 ('blend XYZ into its cyclic permutation YZX','mix(v,v.yzx,t)',lambda x,y,z,t:(x*(1-t)+y*t,y*(1-t)+z*t,z*(1-t)+x*t)),
 ('roll up from the ground, adding t times the absolute depth to y','vec3f(v.x,v.y+abs(v.z)*t,v.z)',lambda x,y,z,t:(x,y+abs(z)*t,z)),
 ('project each coordinate on the shrinking box with half size 1-t','clamp(v,vec3f(t-1.),vec3f(1.-t))',lambda x,y,z,t:tuple(max(t-1,min(1-t,a)) for a in (x,y,z))),
 ('displace x by t times the sine of z in radians','vec3f(v.x+sin(v.z)*t,v.yz)',lambda x,y,z,t:(x+math.sin(z)*t,y,z)),
 ('add t times the cross product of v with (0,1,0)','v+t*cross(v,vec3f(0.,1.,0.))',lambda x,y,z,t:(x-z*t,y,z+x*t)),
 ('move toward the point (0,0,-1) by interpolation fraction t','mix(v,vec3f(0.,0.,-1.),t)',lambda x,y,z,t:(x*(1-t),y*(1-t),z*(1-t)-t))]
WGSL="""@group(0) @binding(0) var<storage,read> source: array<vec4f>;
@group(0) @binding(1) var<storage,read_write> outputData: array<vec4f>;
@compute @workgroup_size(64)
fn deform(@builtin(global_invocation_id) gid: vec3u) {
  let i = gid.x;
  if (i >= min(arrayLength(&source),arrayLength(&outputData))) { return; }
  let v = source[i].xyz;
  let x = clamp(source[i].w,0.,1.);
  let t = CLOCK;
  ROTATIONlet point = FORM;
  outputData[i] = vec4f(point,t);
}"""

def gpu():
    for i,((effect,formula,transform),(clock,curve,time)) in enumerate(itertools.product(TRANSFORMS,TIMELINES)):
        brief=(f'WGSL deform, 64 threads. Map clamped w to t using {clock}. Then {effect}. '
               'Group 0 vec4f buffers, binding 0 reads xyz in [-1,1] plus raw w, binding 1 writes xyz plus t. Guard both sizes.')
        rotation='let c=cos(t);\n  let s=sin(t);\n  ' if i//16<3 else ''
        good=WGSL.replace('CLOCK',curve).replace('ROTATION',rotation).replace('FORM',formula)
        bug=['x*x*x*x','fract(x)','abs(x-.5)','max(.2,x*.7)'][i//16%4]
        bad=good.replace('let t = '+curve+';','let t = '+bug+';')
        stage='sft' if i%16>=13 else 'dpo'
        key=f'gpu_{i}'
        yield pack('webgpu_motion','wgsl',key,brief,good,bad,
             'Derive the deformation from the absolute timeline before writing position and progress together.',stage),good,bad,time,transform

def extras():
    yield from gpu()
    yield from writes()
    yield from handlers()
    yield from releases()
def extra_pairs():
    for r,*_ in extras():
        if 'chosen' in r:yield r
def extra_sft():
    for r,*_ in extras():
        if 'messages' in r:yield r
# Domain mutations and transition guards are separate axes. Each write has a
# positive witness, a rejected state, a stale revision and an outbox failure.
RULES=[
 ('only drafts',"eq(jobs.phase,'draft')",dict(phase='draft'),dict(phase='live')),
 ('only work under active review',"eq(jobs.phase,'review')",dict(phase='review'),dict(phase='draft')),
 ('only published work',"eq(jobs.phase,'live')",dict(phase='live'),dict(phase='review')),
 ('after at least two approvals','gte(jobs.votes,2)',dict(votes=2),dict(votes=1)),
 ('while the retry budget is positive','gt(jobs.retries,0)',dict(retries=1),dict(retries=0)),
 ('if the export has no warnings','eq(jobs.warnings,0)',dict(warnings=0),dict(warnings=2)),
 ('if a preview exists','isNotNull(jobs.preview)',dict(preview='proof'),dict(preview=None)),
 ('if no preview has been set','isNull(jobs.preview)',dict(preview=None),dict(preview='proof')),
 ('for unassigned jobs','isNull(jobs.assignee)',dict(assignee=None),dict(assignee='bee')),
 ('for jobs assigned to the caller','eq(jobs.assignee,actor)',dict(assignee='ash'),dict(assignee='bee')),
 ('when the job is unpinned','eq(jobs.pinned,false)',dict(pinned=False),dict(pinned=True)),
 ('when the owner is the caller','eq(jobs.owner,actor)',dict(owner='ash'),dict(owner='bee')),
 ('if the priority exceeds the warning count','gt(jobs.priority,jobs.warnings)',dict(priority=3,warnings=2),dict(priority=2,warnings=3)),
 ('before the first review vote','eq(jobs.votes,0)',dict(votes=0),dict(votes=1)),
 ('only on flagged exports','gt(jobs.warnings,0)',dict(warnings=1),dict(warnings=0)),
 ('for pinned jobs','eq(jobs.pinned,true)',dict(pinned=True),dict(pinned=False))]
ACTIONS=[
 ('sendToReview','move the job to review and clear the old votes',"phase:'review',votes:0",dict(phase='review',votes=0)),
 ('withdraw','return to draft, unassign and unpin',"phase:'draft',assignee:null,pinned:false",dict(phase='draft',assignee=None,pinned=False)),
 ('publish','publish the job and reset warnings',"phase:'live',warnings:0",dict(phase='live',warnings=0)),
 ('clearProof','discard its preview and reset votes','preview:null,votes:0',dict(preview=None,votes=0)),
 ('claim','assign the active job to the caller','assignee:actor',dict(assignee='ash')),
 ('requeue','add a retry and clear its assignee','retries:sql`${jobs.retries}+1`,assignee:null',lambda r:dict(retries=r['retries']+1,assignee=None)),
 ('raisePriority','increase priority by the number of warnings','priority:sql`${jobs.priority}+${jobs.warnings}`',lambda r:dict(priority=r['priority']+r['warnings'])),
 ('renewQuota','reset retries to three and votes to zero','retries:3,votes:0',dict(retries=3,votes=0)),
 ('quiet','decrease priority by one with a floor of zero','priority:sql`greatest(0,${jobs.priority}-1)`',lambda r:dict(priority=max(0,r['priority']-1))),
 ('escalate','increment the warning count and pin','warnings:sql`${jobs.warnings}+1`,pinned:true',lambda r:dict(warnings=r['warnings']+1,pinned=True)),
 ('handover','transfer ownership to the caller and clear assignment','owner:actor,assignee:null',dict(owner='ash',assignee=None)),
 ('swap','exchange priority with retry budget','priority:sql`${jobs.retries}`,retries:sql`${jobs.priority}`',lambda r:dict(priority=r['retries'],retries=r['priority']))]
WRITE="""import { and, eq, gt, gte, isNotNull, isNull, sql } from 'drizzle-orm';
import { db, jobs, outbox } from './connection.ts';
export async function NAME(tenant:string,id:number,revision:number,actor:string,event:string) {
  return db.transaction(async tx=>{
    const [next]=await tx.update(jobs).set({MUTATION,revision:sql`${jobs.revision}+1`})
      .where(and(eq(jobs.tenant,tenant),eq(jobs.id,id),eq(jobs.revision,revision),GUARD))
      .returning({revision:jobs.revision});
    if (!next) return null;
    await tx.insert(outbox).values({event,tenant,id,actor,action:'NAME'});
    return next.revision;
  });
}"""

def writes():
    for i,((rule,guard,yes,no),(name,description,update,oracle)) in enumerate(itertools.product(RULES,ACTIONS)):
        # A few combinations represent no-ops by construction. Keep actual changes.
        if (name,guard) in [('claim','eq(jobs.assignee,actor)'),('raisePriority','eq(jobs.warnings,0)')]:continue
        q=(f'Drizzle/Postgres transaction. Export {name}(tenant:string,id:number,revision:number,actor:string,event:string). '
           f'On jobs, {description} {rule}. Compare tenant, id and revision. Return null on conflict. '
           'Increment and return revision. Append outbox(event,tenant,id,actor,action=function name) or roll back and throw. Import db and tables from ./connection.ts.')
        good=WRITE.replace('NAME',name).replace('MUTATION',update).replace('GUARD',guard)
        broken=['eq(jobs.tenant,tenant),','eq(jobs.revision,revision),',','+guard,'await tx.insert(outbox).values({event,tenant,id,actor,action:'+repr(name)+'});'][i%4]
        bad=good.replace(broken,'')
        assert bad!=good
        seed=dict(phase='draft',votes=3,warnings=1,retries=2,preview='proof',assignee='bee',owner='kai',pinned=False,priority=6)
        row=seed|yes
        values=oracle(row) if callable(oracle) else oracle
        if all(row[k]==v for k,v in values.items()):continue
        expected=dict(allowed=row,denied=seed|no,after=row|values,action=name,scenario=i%4)
        yield pack('drizzle_write','ts','transaction_'+str(i),q,good,bad,'Guard the write in SQL. A failed outbox insert must roll back the same transaction.',
                   'sft' if i%12 in [1,9] else 'dpo'),good,bad,expected

# Header policies and response builders, plus independent HTTP fixture inputs.
HEADERS=[
 ('x-revision','a nonzero decimal u64 revision','v.parse::<u64>().is_ok_and(|n|n>0)',['1','18'],['0','abc']),
 ('x-preview','preview mode compact or full','matches!(v,"compact"|"full")',['compact','full'],['tiny','fulls']),
 ('x-theme','light, dark or auto','matches!(v,"light"|"dark"|"auto")',['auto','dark'],['','brightness']),
 ('x-channel','a nonempty lowercase ASCII channel','!v.is_empty() && v.bytes().all(|b|b.is_ascii_lowercase())',['ab','main'],['A','1']),
 ('x-fps','a frame rate from 24 through 120 inclusive','v.parse::<u16>().is_ok_and(|f|(24..=120).contains(&f))',['24','120'],['23','121']),
 ('x-retry','an attempt index 0 to 3 inclusive','v.parse::<u8>().is_ok_and(|n|n<4)',['0','3'],['4','-1']),
 ('x-locale','the exact locale en-GB or pt-BR','v=="en-GB" || v=="pt-BR"',['pt-BR','en-GB'],['en','PT']),
 ('x-scope','a comma-separated list with a trimmed export item','v.split(\',\').map(str::trim).any(|s|s=="export")',['a, export','export'],['preexport','exported']),
 ('x-ticket','a parseable UUID','uuid::Uuid::parse_str(v).is_ok()',['3d40f03f-af26-403a-a93e-15fa40ec698f','12345678123412341234123456781234'],['345','000']),
 ('x-issued','a timestamp accepted by jiff::Timestamp','v.parse::<jiff::Timestamp>().is_ok()',['2026-09-03T12:00:00Z','2025-01-01T00:00:00Z'],['2026-13-03T12:00:00Z','today']),
 ('x-axis','exactly one of x, y or z','matches!(v,"x"|"y"|"z")',['x','z'],['xy','a']),
 ('x-density','a finite pixel ratio above zero and at most three','v.parse::<f64>().is_ok_and(|n|n>0.0 && n<=3.0)',['0.5','3'],['NaN','0']),
 ('x-scale','a percentage 1% to 100%','v.strip_suffix(\'%\').and_then(|s|s.parse::<u8>().ok()).is_some_and(|n|(1..=100).contains(&n))',['1%','100%'],['101%','25']),
 ('x-asset','a 6-digit hex RGB triplet without a leading hash','v.len()==6 && v.bytes().all(|b|b.is_ascii_hexdigit())',['AAbb11','0011ff'],['abc','xyzxyz']),
 ('x-slot','an even integer from 2 to 32','v.parse::<u8>().is_ok_and(|n|n>0 && n<=32 && n%2==0)',['2','32'],['1','34']),
 ('x-region','either eu-west or us-east','v=="eu-west" || v=="us-east"',['eu-west','us-east'],['us-west','eu'])]
BODIES=[
 ('return the number of bytes','body.len().to_string()'.replace('body.len()', 's.len()'),'å🔴','6'),
 ('count Unicode scalar values','s.chars().count().to_string()','å🔴','2'),
 ('count nonblank lines','s.lines().filter(|s|!s.trim().is_empty()).count().to_string()','one\n \ntwo','2'),
 ('convert ASCII letters to uppercase','s.to_ascii_uppercase()','Ångle','ÅNGLE'),
 ('collapse Unicode whitespace into single spaces and trim','s.split_whitespace().collect::<Vec<_>>().join(" ")',' a \n b ','a b'),
 ('sort and deduplicate whitespace-separated words joined by commas','s.split_whitespace().collect::<std::collections::BTreeSet<_>>().into_iter().collect::<Vec<_>>().join(",")','beta alpha beta','alpha,beta'),
 ('report the last nonempty slash-delimited segment or empty','s.rsplit(\'/\').find(|x|!x.is_empty()).unwrap_or_default().to_owned()','icons/zoom//','zoom'),
 ('sum parseable whitespace-separated i32 integers as i64','s.split_whitespace().filter_map(|x|x.parse::<i32>().ok()).map(i64::from).sum::<i64>().to_string()','4 3 bad -2','5'),
 ('return the maximum valid unsigned 32-bit duration in comma-separated tokens or zero','s.split(\',\').filter_map(|s|s.trim().parse::<u32>().ok()).max().unwrap_or_default().to_string()','4, 13,x,2','13'),
 ('normalize CRLF pairs to LF','s.replace("\\r\\n","\\n")','red\r\nblue','red\nblue'),
 ('return the first three Unicode scalars','s.chars().take(3).collect::<String>()','a🔴bc','a🔴b'),
 ('reverse Unicode scalar order','s.chars().rev().collect::<String>()','aéü','üéa'),
 ('measure the number of UTF-16 units','s.encode_utf16().count().to_string()','å🔴','3'),
 ('count comma-separated entries whose trimmed value is ok','s.split(\',\').filter(|p|p.trim()=="ok").count().to_string()','ok,token, ok','2'),
 ('remove lines starting with #, joining remaining lines by LF','s.lines().filter(|l|!l.starts_with(\'#\')).collect::<Vec<_>>().join("\\n")','x\n#note\ny','x\ny'),
 ('encode each byte as two lowercase hex digits','s.bytes().map(|b|format!("{b:02x}")).collect::<String>()','hi!','686921')]
HANDLER="""#![forbid(unsafe_code)]
use axum::{body::Bytes, http::{HeaderMap,StatusCode}, response::{IntoResponse,Response}};
pub async fn handle(headers:HeaderMap,body:Bytes)->Response {
    let valid=headers.get(HEADER).and_then(|h|h.to_str().ok()).is_some_and(|v|RULE);
    if !valid { return StatusCode::PRECONDITION_FAILED.into_response(); }
    let Ok(s)=std::str::from_utf8(&body) else { return StatusCode::BAD_REQUEST.into_response(); };
    let result=PROJECT;
    (StatusCode::OK,result).into_response()
}"""
def handlers():
    for i,((header,rule,predicate,valid,invalid),(action,expr,source,want)) in enumerate(itertools.product(HEADERS,BODIES)):
        brief=(f'Rust Axum 0.8.9. Export async handle(HeaderMap,Bytes) returning Response. Require {header} with {rule} or respond 412. '
               f'Reject non-UTF8 with 400. For text {action} with HTTP 200. For example {json.dumps(source,ensure_ascii=False)} yields {json.dumps(want,ensure_ascii=False)}.')
        good=HANDLER.replace('HEADER',json.dumps(header)).replace('RULE',predicate).replace('PROJECT',expr)
        # One failing branch per implementation, including body and status regressions.
        bad=good.replace(*[
            ('if !valid','if valid'),('PRECONDITION_FAILED','UNAUTHORIZED'),
            ('StatusCode::BAD_REQUEST','StatusCode::OK'),('StatusCode::OK,result','StatusCode::CREATED,result')
        ][(i//16+i)%4])
        stage='sft' if (i//16+i)%8==0 else 'dpo'
        row=pack('axum_http','rust','http_'+str(i),brief,good,bad,'Check the precondition before decoding the request and preserve status codes on every branch.',stage)
        yield row,good,bad,dict(header=header,valid=valid,invalid=invalid,source=source,want=want)


# Motion defects at the release boundary. Each timeline has a specific counterexample.
# Integer quarters make the JS and Python witnesses exactly representable.
SCRUB=[
 ('clamp both ends','Math.min(1,Math.max(0,x))','Math.min(1,x)',-1,0,'the playhead moves before its start'),
 ('reverse a clamped scrub','1-Math.min(1,Math.max(x,0))','Math.max(0,1-x)',-.5,1,'reverse travel exceeds the end stop'),
 ('finish at halfway, starting at zero','Math.max(0,Math.min(1,x*2))','Math.max(0,Math.min(1,x/2))',.5,1,'the midpoint never reaches completion'),
 ('use a triangular rise and fall inside [0,1], zero outside','Math.max(0,1-Math.abs(x*2-1))','1-Math.abs(x*2-1)',1.5,0,'overscroll produces negative progress'),
 ('hold through halfway and finish at one','Math.min(1,Math.max(0,2*x-1))','Math.min(1,Math.max(0,2*x))',.5,0,'movement starts during the hold'),
 ('loop continuously with a positive fractional part, resetting at integers','x-Math.floor(x)','x%1',-.25,.75,'reverse scrubbing wraps into a negative frame'),
 ('snap clamped values down to quarters','Math.floor(Math.max(0,Math.min(1,x))*4)/4','Math.round(Math.max(0,Math.min(1,x))*4)/4',.375,.25,'the next chapter appears early'),
 ('use a binary cut at x >= 0.5','x>=.5?1:0','x>.5?1:0',.5,1,'the cut misses its exact boundary'),
 ('ease in quadratically after clamping','Math.min(1,Math.max(0,x))**2','Math.min(1,x**2)',-.5,0,'scrolling upward before entry activates the sequence'),
 ('mirror negative travel, saturating at one','Math.min(1,Math.abs(x))','Math.abs(Math.min(x,1))',-2,1,'fast reverse input escapes the unit range'),
 ('take the square root of clamped progress','Math.sqrt(Math.min(1,Math.max(0,x)))','Math.sqrt(Math.min(1,x))',-.25,0,'rubber banding introduces NaN'),
 ('ease out with a quadratic over clamped progress','1-(1-Math.max(0,Math.min(1,x)))**2','1-(1-Math.max(0,x))**2',1.5,1,'the end state rewinds on overscroll'),
 ('activate only on the half-open interval [0,1)','x>=0&&x<1?1:0','x>=0&&x<=1?1:0',1,0,'adjacent chapters activate together'),
 ('use cubic smoothstep inside [0,1] and hold endpoints','x<0?0:x>1?1:x*x*(3-2*x)','x*x*(3-2*x)',1.5,1,'the completed transition collapses past the endpoint'),
 ('hold the opening pose until x reaches one, then show the end permanently','Number(x>=1)','Number(x===1)',2,1,'skipping the last exact frame resets the pose'),
 ('advance by quarter steps, snapping clamped values upward','Math.ceil(Math.max(0,Math.min(x,1))*4)/4','Math.floor(Math.max(0,Math.min(x,1))*4)/4',.125,.25,'the indicator lags one snap point')]
PROJECTIONS=[
 ('track','rail offset in px from 0 to -800','-800*t',lambda t:-800*t),
 ('lens','zoom factor from 1 to 3','1+2*t',lambda t:1+2*t),
 ('orbit','turntable angle in degrees from -90 to 90','180*t-90',lambda t:180*t-90),
 ('fog','squared remaining opacity','(1-t)**2',lambda t:(1-t)**2),
 ('mask','circle radius in percent from 4 to 84','4+80*t',lambda t:4+80*t),
 ('curtain','inset tuple [top,right,bottom,left] from [0,100,0,0] to all zeros','[0,100*(1-t),0,0]',lambda t:[0,100*(1-t),0,0]),
 ('layer','parallax offsets at opposing speeds +128 and -32','[128*t,-32*t]',lambda t:[128*t,-32*t]),
 ('blend','linear start and end weights as a tuple','[1-t,t]',lambda t:[1-t,t]),
 ('strip','fractional frame index from 0 through 23','23*t',lambda t:23*t),
 ('fill','bar width as a percentage string','String(100*t)+"%"',lambda t:f'{100*t:g}%'),
 ('depth','camera coordinates from [0,2,8] to [3,2,3]','[3*t,2,8-5*t]',lambda t:[3*t,2,8-5*t]),
 ('dash','remaining SVG stroke length from 256 to 0','256*(1-t)',lambda t:256*(1-t)),
 ('line','tracking in em from -.125 to .125','t/4-.125',lambda t:t/4-.125),
 ('glow','blur radius easing quadratically from 0 to 32','32*t*t',lambda t:32*t*t),
 ('dolly','camera distance from 16 to 8','16-8*t',lambda t:16-8*t),
 ('duplex','object with numeric front and back opacities from 1/0 to 0/1','{front:1-t,back:t}',lambda t:dict(front=1-t,back=t))]
def releases():
    from v4_diversity import AUD,PASS
    for i,((rule,fix,bug,x,t,impact),(name,output,formula,expected)) in enumerate(itertools.product(SCRUB,PROJECTIONS)):
        fp=f'src/lib/motion/{name}.ts'
        bad=f'export function {name}(x: number) {{\n  const t = {bug};\n  return {formula};\n}}'
        good=bad.replace('const t = '+bug+';','const t = '+fix+';')
        wish=json.dumps(expected(t),separators=(',',':'))
        test=(f'const value = {name}({x});\nif (JSON.stringify(value) !== JSON.stringify({wish})) '
              f'throw Error("incorrect {name} at {x}");')
        failing=json.dumps(dict(verdict='FAIL',escalation_reason=None,
            findings=[dict(file=fp,line=2,severity='blocker',title=impact.capitalize(),evidence=bad.splitlines()[1].strip(),
                impact=f'At x={x}, {impact}. The required {name} output is {wish}.')],
            patches=[dict(file=fp,search=bad.splitlines()[1],replace=good.splitlines()[1],
                rationale=f'To compute {output}, first {rule}.')],regression_test_patch=test))
        def prompt(code):
            return f'Audit {chr(96)}{fp}{chr(96)} before shipping. For finite scroll input x, {rule}. Return {output} using that progress. Interpolate linearly unless specified. Include an executable TypeScript regression assertion for a blocker.\n'+fence('',code)
        system=dict(role='system',content=AUD)
        if i%16>=14:
            for clean in (True,False):
                row=supervised(f'v4_release_{i}_{"pass" if clean else "fail"}',prompt(good if clean else bad),
                   json.dumps(PASS) if clean else failing,'ship_auditor')
                row['messages'].insert(0,system)
                yield row,good,bad,failing
        else:
            yield dict(id=f'dpo_release_{i}',category='ship_auditor_contrastive',
                       prompt_messages=[system,user(prompt(bad))],chosen=failing,rejected=json.dumps(PASS)),good,bad,failing

