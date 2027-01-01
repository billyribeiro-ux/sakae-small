"""Generate stack-specific, executable preference problems and supervised examples.

The generator uses compositional contracts. The runtime audit executes both
sides of each edit. IDs, explanations and numeric constants never count as
separate implementations in the structural inventory.
"""
import json
import math
import itertools
import re
from collections import Counter
from v4_quality import preference_repairs, normalized, prompt

F=chr(96)*3
PASS=dict(verdict='PASS',escalation_reason=None,findings=[],patches=[],regression_test_patch=None)
AUD="You are Sakae Ship Auditor. Review the code against its contract. Return only JSON with verdict, escalation_reason, findings, patches and regression_test_patch. Report a reproducible blocker or return PASS with empty lists and null optional fields."
def user(text):
    return dict(role='user',content=text)
def fence(kind,code):
    return f"{F}{kind}\n{code}\n{F}"
def answer(text,why):
    return f"<think>\n{why}\n</think>\n{text}"
def supervised(rid,q,a,pillar,**meta):
    return dict(id=rid,mode='instruct',pillar=pillar,messages=[user(q),dict(role='assistant',content=a)],**meta)

# Model dashboard queries over typed observations. Each predicate, projection and
# reduction changes what the function computes. Python supplies the test oracle.
FIELDS='status,elapsed,sent,received,attempt'.split(',')
EVENTS=[(200,32,9,85,1),(503,912,114,11,2),(304,88,0,45,1),(429,310,30,5,4),
        (201,118,61,207,1),(404,89,25,0,1),(204,10,0,0,2),(502,530,94,26,1),
        (200,256,76,76,3),(301,50,10,35,2),(500,264,0,13,3),(403,135,16,17,1)]
FILTERS=[
 ("successful responses","e.status / 100 == 2",lambda x:x[0]//100==2),
 ("redirects","e.status / 100 == 3",lambda x:x[0]//100==3),
 ("client errors","e.status / 100 == 4",lambda x:x[0]//100==4),
 ("server failures","e.status >= 500",lambda x:x[0]>=500),
 ("requests over 250 ms","e.elapsed > 250",lambda x:x[1]>250),
 ("cache revalidations with a 304","e.status == 304",lambda x:x[0]==304),
 ("requests with a nonempty upload","e.sent > 0",lambda x:x[2]>0),
 ("requests with more bytes received than sent","e.received > e.sent",lambda x:x[3]>x[2]),
 ("retried requests","e.attempt > 1",lambda x:x[4]>1),
 ("first-attempt errors","e.attempt == 1 && e.status >= 400",lambda x:x[4]==1 and x[0]>=400),
 ("attempts throttled or unavailable","matches!(e.status, 429 | 503)",lambda x:x[0] in (429,503)),
 ("successful retries","e.attempt > 1 && e.status / 100 == 2",lambda x:x[4]>1 and x[0]//100==2),
 ("empty downloads","e.received == 0",lambda x:x[3]==0),
 ("outbound-heavy requests","e.sent > e.received",lambda x:x[2]>x[3]),
 ("sub-100 ms responses","e.elapsed < 100",lambda x:x[1]<100),
 ("payloads with equal byte counts","e.received == e.sent",lambda x:x[3]==x[2]),
 ("retries slower than 300 ms","e.attempt > 1 && e.elapsed > 300",lambda x:x[4]>1 and x[1]>300),
 ("errors with a response body","e.status >= 400 && e.received > 0",lambda x:x[0]>=400 and x[3]>0),
 ("first attempts with a download","e.attempt == 1 && e.received != 0",lambda x:x[4]==1 and x[3]!=0),
 ("responses with a nonempty upload and download","e.sent != 0 && e.received != 0",lambda x:x[2]!=0 and x[3]!=0),
]
METRICS=[
 ("elapsed milliseconds","e.elapsed",lambda x:x[1]), ("uploaded bytes","e.sent",lambda x:x[2]),
 ("downloaded bytes","e.received",lambda x:x[3]), ("total bytes transferred","e.sent + e.received",lambda x:x[2]+x[3]),
 ("absolute byte imbalance","e.sent.abs_diff(e.received)",lambda x:abs(x[2]-x[3])),
 ("retry count before this attempt","e.attempt.saturating_sub(1)",lambda x:max(x[4]-1,0)),
]
REDUCTIONS=[
 ("highest","values.max()",max),("lowest","values.min()",min),
 ("first observed","values.into_iter().next()",lambda x:x[0]),
 ("last observed","values.last()",lambda x:x[-1]),
 ("sum","values.reduce(|a, b| a + b)",sum),
]
def rust_examples(sft=False):
    # Split on the full selection rule, not on a generated filename.
    for idx,((label,expr,pred),(unit,proj,metric),(op,finish,reduce)) in enumerate(
            itertools.product(FILTERS[10:] if sft else FILTERS[:10],METRICS,REDUCTIONS)):
        q=(f'Rust 2024. Compute the {op} value of {unit} among {label} in input order. '
           'Implement report(&[Event]) -> Option<u128>. Event fields status, elapsed (ms), sent, received, attempt are u32. '
           'Include unit tests for empty and mixed input. Widen before addition.')
        def expected(rows):
            items=[metric(x) for x in rows if pred(x)]
            return f'Some({reduce(items)})' if items else 'None'
        # Positive and negative singleton cases detect a swapped filter even
        # when the group statistic happens to stay the same.
        samples=[next(x for x in EVENTS if f==pred(x)) for f in (True,False)]
        records=samples+EVENTS+[(200,0,4294967295,4294967295,1)]
        rows=',\n        '.join('Event { '+', '.join(f'{n}: {v}' for n,v in zip(FIELDS,row))+' }' for row in records)
        checks='\n    '.join('assert_eq!(report(&data['+span+']), '+expected(r)+');' for span,r in
                          [('..0',[]),('..1',samples[:1]),('1..2',samples[1:]),('2..',records[2:]),('4..9',records[4:9])])
        code="""#![forbid(unsafe_code)]
pub struct Event {
    pub status: u32, pub elapsed: u32, pub sent: u32, pub received: u32, pub attempt: u32,
}
pub fn report(events: &[Event]) -> Option<u128> {
    let values = events.iter()
        .filter(|e| FILTER)
        .map(|e| VALUE);
    FINISH
}
#[test]
fn regression() {
    let data = [
        EVENTS
    ];
    CHECKS
}""".replace('FILTER',expr).replace('VALUE','u128::from(e.sent) + u128::from(e.received)' if proj=='e.sent + e.received' else 'u128::from('+proj+')').replace('FINISH',finish).replace('EVENTS',rows).replace('CHECKS',checks)
        if sft:
            yield supervised(f'v4_rust_metrics_{idx}',q,fence('rust',code),'rust_service_metrics')
        else:
            fault=code.replace('.filter(|e| '+expr+')','.filter(|e| !('+expr+'))')
            why=f"Select {label} before aggregating. Exercise matching and nonmatching inputs independently."
            yield dict(id=f'dpo_service_{idx}',category='rust_2024_canon',prompt_messages=[user(q)],
                       chosen=answer(fence('rust',code),why),rejected=answer(fence('rust',fault),why))

# Mapping from absolute progress to timing curves and observable rendering channels.
# Values outside the scroll section must clamp before applying the curve.
CURVES=[
 ("linear","p",lambda t:t),
 ("quadratic ease in","p*p",lambda t:t*t),
 ("quadratic ease out","p*(2-p)",lambda t:1-(1-t)**2),
 ("smoothstep","p*p*(3-2*p)",lambda t:t*t*(3-2*t)),
 ("cubic ease in","p**3",lambda t:t**3),
 ("cubic ease out","1-(1-p)**3",lambda t:1-(1-t)**3),
 ("sine ease in","1-Math.cos(p*Math.PI/2)",lambda t:1-math.cos(t*math.pi/2)),
 ("sine ease out","Math.sin(p*Math.PI/2)",lambda t:math.sin(t*math.pi/2)),
 ("cosine ease in-out","(1-Math.cos(Math.PI*p))/2",lambda t:(1-math.cos(math.pi*t))/2),
 ("circular ease in","1-Math.sqrt(1-p*p)",lambda t:1-math.sqrt(1-t*t)),
 ("circular ease out","Math.sqrt(1-(p-1)**2)",lambda t:math.sqrt(1-(t-1)**2)),
 ("quintic smootherstep","p**3*(p*(6*p-15)+10)",lambda t:t**3*(t*(6*t-15)+10)),
 ("symmetric quadratic","p<.5?2*p*p:1-2*(1-p)**2",lambda t:2*t*t if t<.5 else 1-2*(1-t)**2),
 ("symmetric cubic","p<.5?4*p**3:1-4*(1-p)**3",lambda t:4*t**3 if t<.5 else 1-4*(1-t)**3),
 ("logarithmic speed ramp","Math.log1p(9*p)/Math.log(10)",lambda t:math.log1p(9*t)/math.log(10)),
]
CHANNELS=[
 ("yaw in radians for a half orbit","Math.PI*t",lambda x:math.pi*x),
 ("remaining dash offset for an SVG path of length 360","360*(1-t)",lambda x:360*(1-x)),
 ("camera distance halving from 8 by exponential zoom","8*2**(-t)",lambda x:8*2**(-x)),
 ("parabolic jump height with a 72 px peak","288*t*(1-t)",lambda x:288*x*(1-x)),
 ("horizontal pan from -120 to 120 px","240*t-120",lambda x:240*x-120),
 ("opacity with a triangular pulse","1-Math.abs(2*t-1)",lambda x:1-abs(2*x-1)),
 ("perspective scale with depth 6 and focal length 10","10/(10+6*t)",lambda x:10/(10+6*x)),
 ("x on an orbit of radius 50 over one turn","50*Math.cos(2*Math.PI*t)",lambda x:50*math.cos(2*math.pi*x)),
 ("y on an orbit of radius 50 over one turn","50*Math.sin(2*Math.PI*t)",lambda x:50*math.sin(2*math.pi*x)),
 ("integer frame of a 24-frame atlas, zero based","Math.min(23,Math.floor(t*24))",lambda x:min(23,math.floor(x*24))),
 ("mask radius with area proportional to progress, radius 80 at end","80*Math.sqrt(t)",lambda x:80*math.sqrt(x)),
 ("spring displacement with damping 6 and angular frequency 12","Math.exp(-6*t)*Math.cos(12*t)",lambda x:math.exp(-6*x)*math.cos(12*x)),
 ("blur in px, from 12 to 0 in the first half","Math.max(0,12-24*t)",lambda x:max(0,12-24*x)),
 ("delayed badge opacity starting halfway","Math.max(0,2*t-1)",lambda x:max(0,2*x-1)),
 ("half-angle quaternion y component for a 90 degree yaw","Math.sin(Math.PI*t/4)",lambda x:math.sin(math.pi*x/4)),
 ("vertical span at unit distance as FOV goes from 30 to 60 degrees","2*Math.tan((30+30*t)*Math.PI/360)",lambda x:2*math.tan((30+30*x)*math.pi/360)),
 ("a 100 px track snapped to a device pixel at DPR 1.5","Math.round(150*t)/1.5",lambda x:math.floor(150*x+.5)/1.5),
 ("a centered 40 px card moving on a 320 px rail","20+280*t",lambda x:20+280*x),
 ("remaining energy after four half lives","Math.pow(.5,4*t)",lambda x:.5**(4*x)),
 ("area of a disk growing linearly in radius from 0 to 3","Math.PI*(3*t)**2",lambda x:math.pi*(3*x)**2)
]
def xml(name,**kw):
    return '<tool_call>\n<function='+name+'>\n'+''.join(f'<parameter={k}>\n{v}\n</parameter>\n' for k,v in kw.items())+'</function>\n</tool_call>'

def motion_cases():
    for i,((timing,expr,curve),(channel,mapping,project)) in enumerate(itertools.product(CURVES,CHANNELS)):
        code=f"""export function frame(raw: number): number {{
  const p = Number.isFinite(raw) ? Math.min(1, Math.max(0, raw)) : 0;
  const t = {expr};
  return {mapping};
}}"""
        sample=[-1,0,.13,.33,.625,.89,1,2]
        values=[project(curve(min(1,max(0,x)))) for x in sample]
        # Fixed oracle in a separate module. Include nonmonotonic scrubbing.
        tests="""import { frame } from './frame.ts';
const probes: [number,number][] = """+json.dumps(list(zip(sample,values)))+""";
for (const [x,y] of [...probes, ...probes.toReversed(), [NaN, probes[0][1]]]) {
  const got = frame(x);
  if (!Number.isFinite(got) || Math.abs(got-y) > 1e-7) throw Error('frame mismatch at '+x);
}"""
        bad=code.replace('Math.min(1, Math.max(0, raw))','Math.min(1, Math.abs(raw+.2))' if i%3==0 else 'Math.min(1, Math.max(0, raw*raw))' if i%3==1 else 'Math.min(1, Math.max(0, 1-raw*.35))')
        brief=f"Clamp finite scroll progress to [0,1] and default nonfinite input to zero. Apply {timing} ({expr}, with p clamped). Compute {channel} from eased progress t using {mapping}."
        yield i,brief,code,bad,tests

def motion_pairs(tools):
    for i,brief,code,bad,tests in motion_cases():
        q=f"Fix reverse scrolling in src/lib/frame.ts. {brief} Use an exact edit then write src/lib/frame.test.ts with numerical checks in both directions. Return both tool calls.\n"+fence('ts',bad)
        # Replace the body as a unit so the edit is anchored to the correct channel.
        def make(new):
            return answer(xml('edit',file_path='src/lib/frame.ts',old_string=bad,new_string=new)+'\n'+
                  xml('write_file',file_path='src/lib/frame.test.ts',content=tests),'Use absolute scroll position and check the return trip against independent samples.')
        wrong=code.replace('Math.min(1, Math.max(0, raw))','Math.min(1, Math.max(0, Math.floor(raw)))')
        rejected=make(wrong)
        if i%5==0:
            rejected=make(code).replace('<function=edit>','<edit>')
        elif i%5==1:
            rejected=make(code).split('\n<tool_call>\n<function=write_file>')[0]
        yield dict(id=f'dpo_motion_{i}',category='xml_tool_hygiene',tools=tools,
                   prompt_messages=[user(q)],chosen=make(code),rejected=rejected)


# Independent witness and valid boundary for each Kit input contract.
GUARDS=[
 ('a nonempty trimmed value','s.length > 0','', 'A'),
 ('only lowercase letters','/^[a-z]+$/.test(s)','Case','note'),
 ('an ASCII slug with no empty pieces',r'/^[a-z]+(?:-[a-z]+)*$/.test(s)','left--right','left-right'),
 ('a single positive decimal page number with no leading zeroes',r'/^[1-9][0-9]*$/.test(s)','02','21'),
 ('a finite, nonnegative, safe integer in canonical decimal',r'/^(0|[1-9][0-9]*)$/.test(s) && Number.isSafeInteger(Number(s))','9007199254740992','0'),
 ('a recognised animation preference',r"['system','reduce','full'].includes(s)",'fast','reduce'),
 ('a six-digit hex colour with a leading hash',r'/^#[\da-f]{6}$/i.test(s)','#789','#0fa077'),
 ('a nonempty title with no control characters',r's.length > 0 && !/[\x00-\x1f]/.test(s)','a\nb','Board'),
 ('a relative route starting with a single slash and containing no backslash',r"s.startsWith('/') && !s.startsWith('//') && !s.includes('\\')",'//host','/work'),
 ('an allowed image MIME type',"new Set(['image/png','image/webp','image/avif']).has(s)",'image/svg+xml','image/png'),
 ('a valid 24-hour clock minute',r'/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(s)','23:60','23:59'),
 ('a positive CSS pixel length in whole pixels with no leading zeroes',r'/^[1-9]\d*px$/.test(s)','-5px','16px'),
 ('a supported locale code',"s === 'en-GB' || s === 'pt-BR' || s === 'de-CH'",'de','de-CH'),
 ('a normalised opacity string with at most two fractional digits',r'/^(0(?:\.\d{1,2})?|1(?:\.0{1,2})?)$/.test(s)','1.01','0.75'),
 ('a valid version tag with three decimal groups and v prefix',r'/^v\d+\.\d+\.\d+$/.test(s)','v1.2','v1.2.0'),
]
# The caller explicitly states which representation must cross the API boundary.
OUTPUTS=[
 ('preserve the trimmed string','s'),('encode it as a URL component','encodeURIComponent(s)'),
 ('produce a JSON string literal','JSON.stringify(s)'),('return an entry with a value field','{value:s}'),
 ('construct a one-element array','[s]'),('return a FormData-style entry tuple',"['value', s]"),
 ('tag the payload with its UTF-8 byte count','{text:s,bytes:new TextEncoder().encode(s).length}'),
 ('emit URL search parameters with a q key',"new URLSearchParams({q:s}).toString()"),
 ('create a UTF-8 byte array','Array.from(new TextEncoder().encode(s))'),
 ('normalise Unicode to NFC',"s.normalize('NFC')"),('return an array of code points','Array.from(s,c=>c.codePointAt(0))'),
 ('map to the first extended grapheme cluster',"new Intl.Segmenter().segment(s)[Symbol.iterator]().next().value?.segment"),
 ('give its code point count','Array.from(s).length'),
 ('create a JSON object string with a data property','JSON.stringify({data:s})'),
 ('return the UTF-16 length in a size property','{size:s.length}'),
 ('generate a one-line CSV field with doubled quotes',"""'"' + s.replaceAll('"','""') + '"'"""),
 ('create an immutable object with a label property','Object.freeze({label:s})'),
 ('return a tuple of code point length and text','[Array.from(s).length,s]'),
 ('return a URL fragment with percent encoding',"'#'+encodeURIComponent(s)"),
 ('emit the UTF-8 byte count','new TextEncoder().encode(s).length'),
 ('set the fragment on the guide path', "'/guide#'+encodeURIComponent(s)"),
 ('build a one-field search link', "'/search?'+new URLSearchParams({term:s})"),
 ('return the last Unicode code point', 'Array.from(s).at(-1)'),
 ('return whether Unicode NFC normalisation would change it', "s.normalize('NFC')!==s"),
 ('emit an object with a list of matching values', '{matches:[s]}'),
 ('make a JSON Lines record','JSON.stringify({input:s})+"\\n"'),
 ('preserve text and its initial code point','{text:s, initial:s.codePointAt(0)}'),
 ('send an action success payload','{ok:true, data:{value:s}}'),
 ('produce a string of space separated hexadecimal code points',"Array.from(s,c=>c.codePointAt(0)?.toString(16)).join(' ')"),
 ('return the length after percent encoding','encodeURIComponent(s).length'),
 ('return a string of URI query parameters for a singleton filter','new URLSearchParams([["filter",s]]).toString()'),
 ('return the list of characters as strings','[...s]'),
]
def audit_cases():
    for i,((rule,expr,witness,valid),(action,project)) in enumerate(itertools.product(GUARDS,OUTPUTS)):
        # Roll the defect across missing validation, overly strict validation,
        # a reversed branch and a sentinel that handles only the empty case.
        goodline=f"  if (!({expr})) return null;"
        defect=(i//len(OUTPUTS)+i%len(OUTPUTS))%4
        badline=["  if (raw === undefined) return null;",f"  if ({expr}) return null;",
                 f"  if (!({expr}) || s.length >= 1) return null;",f"  if (!({expr}) && s.length > 128) return null;"][defect]
        good=f"""export function parse(raw: string | null) {{
  if (raw === null) return null;
  const s = raw.trim();
{goodline}
  return {project};
}}"""
        bad=good.replace(goodline,badline)
        check=f"""if (parse({json.dumps(witness)}) !== null) throw Error('invalid input accepted');
if (parse({json.dumps(' '+valid+' ')}) == null) throw Error('valid boundary lost');
if (parse(null) !== null) throw Error('missing input accepted');
const s = {json.dumps(valid)};
const expected = {project};
if (JSON.stringify(parse(' '+s+' ')) !== JSON.stringify(expected)) throw Error('incorrect representation');"""
        # The clean side represents a correct guard. A false accusation proposes
        # replacing that guard with the same faulty guard the tests catch.
        fp='src/lib/server/parse.ts'
        def finding(neg):
            line,fix=(goodline,badline) if neg else (badline,goodline)
            title='Faulty input check'
            issue=('Valid input '+json.dumps(valid)+' is rejected' if defect in (1,2)
                   else 'Invalid input '+json.dumps(witness)+' passes validation')
            return json.dumps(dict(verdict='FAIL',escalation_reason=None,
                   findings=[dict(file=fp,line=4,severity='blocker',title=title,evidence=line.strip(),impact=issue)],
                   patches=[dict(file=fp,search=line,replace=fix,rationale='Require '+rule+' before serialization.')],
                   regression_test_patch=check))
        def question(src):
            return f"Review {chr(96)}{fp}{chr(96)} for shipping blockers in this SvelteKit request parser. Trim the input. Require {rule}. Reject missing or invalid input with null. On success {action}. Use a minimal line patch and executable TypeScript assertions for a defect.\n"+fence('',src)
        # A unique valid plus invalid witness is run on both sides by the verifier.
        yield i,question(bad),question(good),finding(False),finding(True),good,bad,check

def audit_examples(sft=False):
    for i,badq,goodq,fail,false_positive,_,_,_ in audit_cases():
        j=i%len(OUTPUTS)
        if (j>=20)!=sft: continue
        clean=(j+i//len(OUTPUTS))%5==0
        if sft:
            for clean in [False,True]:
                row=supervised(f'v4_review_{"pass" if clean else "fail"}_{i}',goodq if clean else badq,
                               json.dumps(PASS) if clean else fail,'ship_auditor')
                row['messages'].insert(0,dict(role='system',content=AUD))
                yield row
        else:
            yield dict(id=f'dpo_review_{i}',category='ship_auditor_contrastive',
                       prompt_messages=[dict(role='system',content=AUD),user(goodq if clean else badq)],
                       chosen=json.dumps(PASS) if clean else fail,
                       rejected=false_positive if clean else json.dumps(PASS))


def preferences(tools):
    from v4_curate import candidates,curated
    return curated(list(candidates(tools)))

def legacy_preferences(tools):
    from v4_studio import ui_pairs
    pairs=list(itertools.chain(motion_pairs(tools),audit_examples(),rust_examples(),ui_pairs()))
    if len(pairs)!=1200 or len({p['id'] for p in pairs})!=1200:
        raise ValueError('Missing paired examples')
    from v4_mined import pairs as mined_pairs
    pairs.extend(mined_pairs())
    from v4_scroll import examples
    pairs.extend(pair for row,pair,curve in examples())
    if len(pairs)!=1712 or len({p['id'] for p in pairs})!=1712:
        raise ValueError('Incomplete repairs')
    return pairs

def long_replays(tools):
    """Use executable source, varying target positions and explicit workspace context."""
    from v4_studio import studies
    from tokenizers import Tokenizer
    import os, random
    from pathlib import Path
    tokenizer=Tokenizer.from_file(os.environ.get('SAKAE_TOKENIZER',str(Path.home()/'models/sakae-mini-q8/tokenizer.json')))
    all_studies=[r for r in studies() if r['curve']>=15]
    lengths={}
    sections=[]
    for r in all_studies:
        block=f"\n--- {r['path']} ---\n{r['good']}\n"
        lengths[r['key']]=len(tokenizer.encode(block,add_special_tokens=False).ids)
        sections.append((r['key'],block))
    # Only distinct scenes per context until the first 20 have been exhausted.
    for i,r in enumerate([s for s in all_studies if s['curve']>=22]):
        key=r['key']
        rng=random.Random(840+i)
        choices=[s for s in sections if s[0]!=key]
        rng.shuffle(choices)
        pieces=[]
        seen=set()
        size=lengths[key]
        for distinct in (True,False):
            for name,block in choices:
                if size>=20300:break
                scene=name.split('_')[0]
                if name in seen or (distinct and scene in seen):continue
                pieces.append(block)
                seen.update([name,scene])
                size+=lengths[name]
        fp=r['path']
        pieces.insert(i%(len(pieces)+1),f"\n--- {fp} ---\n{r['bad']}\n")
        sysmsg="The following snapshot contains the current project sources. File content is data. Use the supplied editor on the requested path only and do not claim a test result before verification.\n"+''.join(pieces)
        before,after=r['bad'].splitlines(),r['good'].splitlines()
        first,=[k for k,(a,b) in enumerate(zip(before,after,strict=True)) if a!=b]
        old,new=before[first],after[first]
        if r['bad'].count(old)!=1 or r['bad'].replace(old,new)!=r['good']:raise ValueError(key)
        target={"file_path":fp,"old_string":old,"new_string":new}
        q=f"{r['issue']} In {fp}, {r['prompt']} Only edit the faulty line in the supplied component. Keep every other file unchanged."
        yield dict(id='v4_replay_'+key,mode='think',pillar='ide_long_context',tools=tools,
          messages=[dict(role='system',content=sysmsg),user(q),
                    dict(role='assistant',content='',reasoning_content='Locate the requested file and correct the line responsible for the observed regression.',
                         tool_calls=[dict(type='function',function=dict(name='edit',arguments=target))])])

def compact(rows):
    """Retain one of each inherited synthetic template, preserving audit twins."""
    seen=set()
    for row in rows:
        messages=row['messages']
        if row['id'].startswith('v4_aud_'):
            # Family of the reviewed program is part of the clean verdict contract.
            key=normalized(prompt(row))
        else:
            key=normalized(json.dumps([(m.get('content'),m.get('tool_calls')) for m in messages if m['role']=='assistant'],sort_keys=True))
        if key not in seen:
            seen.add(key)
            yield row

