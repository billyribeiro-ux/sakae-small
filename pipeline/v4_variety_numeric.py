"""Auditable numeric kernels. Generate test oracles separately from the emitted Rust."""
from collections import Counter
import itertools, math, random
from v4_diversity import FILTERS, METRICS, EVENTS
from v4_integrations import WINDOWS, FINISH

EVENT='pub struct Event { pub status:u32, pub elapsed:u32, pub sent:u32, pub received:u32, pub attempt:u32 }'
PROJECT=[
    ('elapsed milliseconds','u128::from(e.elapsed)',lambda e:e[1]),
    ('bytes sent','u128::from(e.sent)',lambda e:e[2]),
    ('received bytes','u128::from(e.received)',lambda e:e[3]),
    ('wire volume','u128::from(e.sent) + u128::from(e.received)',lambda e:e[2]+e[3]),
    ('upload/download distance in bytes','u128::from(e.sent.abs_diff(e.received))',lambda e:abs(e[2]-e[3])),
    ('the retry index (first attempt is index zero)','u128::from(e.attempt.saturating_sub(1))',lambda e:max(0,e[4]-1)),
    ('whole milliseconds beyond the 100 ms service budget','u128::from(e.elapsed.saturating_sub(100))',lambda e:max(0,e[1]-100)),
    ('uncompressed download blocks of 1024 bytes rounded up','u128::from(e.received.div_ceil(1024))',lambda e:(e[3]+1023)//1024),
    ('whole sent bytes per millisecond with a 1 ms minimum interval','u128::from(e.sent / e.elapsed.max(1))',lambda e:e[2]//max(1,e[1])),
    ('positive response amplification in bytes','u128::from(e.received.saturating_sub(e.sent))',lambda e:max(e[3]-e[2],0)),
    ('bytes transmitted over all attempts if the body was identical each time','u128::from(e.sent) * u128::from(e.attempt)',lambda e:e[2]*e[4]),
    ('elapsed time rounded up into 60 Hz frame slots','(u128::from(e.elapsed) * 60).div_ceil(1000)',lambda e:(e[1]*60+999)//1000),
]
# Execution uses independent scalar Python arithmetic. None maps to a missing measurement.
STATS=[
 ('spread','peak-to-peak spread','Some(values.clone().max()? - values.min()?)',lambda x:max(x)-min(x)),
 ('second','second-largest distinct measurement, or None without two distinct values',
  'let high = values.clone().max()?;\n    values.filter(|&v| v != high).max()',lambda x:sorted(set(x))[-2] if len(set(x))>1 else None),
 ('median','lower median (index (n-1)/2 after sorting)',
  'let mut data: Vec<_> = values.collect();\n    let k = data.len().checked_sub(1)? / 2;\n    Some(*data.select_nth_unstable(k).1)',lambda x:sorted(x)[(len(x)-1)//2]),
 ('movement','total absolute change between successive retained measurements in arrival order',
  'let mut last = values.next()?;\n    values.try_fold(0_u128, |sum, n| {\n        let delta = last.abs_diff(n);\n        last = n;\n        sum.checked_add(delta)\n    })',
  lambda x:sum(abs(a-b) for a,b in zip(x,x[1:]))),
 ('mode_count','frequency of the most common measurement',
  'let mut counts = std::collections::BTreeMap::new();\n    for n in values { *counts.entry(n).or_insert(0_u128) += 1; }\n    counts.into_values().max()',lambda x:max(Counter(x).values())),
 ('changes','number of strict decreases between consecutive retained measurements',
  'let first = values.next()?;\n    Some(values.fold((first, 0_u128), |(prev, n), v| (v, n + u128::from(v < prev))).1)',lambda x:sum(b<a for a,b in zip(x,x[1:]))),
 ('above_entry','how many later retained measurements strictly exceed the first',
  'let initial = values.next()?;\n    Some(values.filter(|&x| x > initial).count() as u128)',lambda x:sum(v>x[0] for v in x)),
 ('percentile','nearest-rank p90',
  'let mut data: Vec<_> = values.collect();\n    let rank = data.len() - data.len()/10;\n    Some(*data.select_nth_unstable(rank.checked_sub(1)?).1)',lambda x:sorted(x)[len(x)-len(x)//10-1]),
 ('peak_fall','largest fall from any earlier high, zero if none',
  'let first = values.next()?;\n    Some(values.fold((first, 0_u128), |(high, worst), v| {\n        (high.max(v), worst.max(high.saturating_sub(v)))\n    }).1)',lambda x:max(max(x[:i+1])-v for i,v in enumerate(x))),
 ('mean','integer average rounded up',
  'let n = values.clone().count() as u128;\n    if n == 0 { return None; }\n    Some(values.try_fold(0_u128, u128::checked_add)?.div_ceil(n))',lambda x:(sum(x)+len(x)-1)//len(x)),
 ('distinct','number of distinct measurements',
  'let set: std::collections::BTreeSet<_> = values.collect();\n    (!set.is_empty()).then_some(set.len() as u128)',lambda x:len(set(x))),
 ('run','length of the longest strictly rising contiguous run after filtering',
  'let first = values.next()?;\n    let (_, _, best) = values.fold((first, 1_u128, 1_u128), |(prev, len, best), v| {\n        let now = if v > prev { len + 1 } else { 1 };\n        (v, now, best.max(now))\n    });\n    Some(best)',
  lambda x:max(j-i+1 for i in range(len(x)) for j in range(i,len(x)) if all(a<b for a,b in zip(x[i:j],x[i+1:j+1])))),
 ('max_at','zero-based position of the first maximum in the retained sequence',
  'let peak = values.clone().max()?;\n    values.position(|v| v == peak).map(|p| p as u128)',lambda x:x.index(max(x))),
 ('latest_jump','absolute difference between the last two retained values, or None for one',
  'let mut newest = values.rev();\n    Some(newest.next()?.abs_diff(newest.next()?))',lambda x:abs(x[-1]-x[-2]) if len(x)>1 else None),
 ('last_window','saturating sum of the last three retained measurements, including partial windows',
  'values.rev().take(3).reduce(u128::saturating_add)',lambda x:min(sum(x[-3:]),2**128-1)),
]
def metrics_cases():
    rng=random.Random(98)
    def sample():
        return (rng.choice([200,304,401,429,500,503]),rng.choice([0,31,101,322,4500,2**32-1]),
                rng.choice([0,1,108,999,4111,2**32-1]),rng.choice([0,1,108,3201,100000,2**32-1]),rng.randint(1,5))
    probes=[[],EVENTS,EVENTS[::-1],EVENTS*2]+[[sample() for _ in range(rng.randint(3,25))] for _ in range(46)]
    from v4_similarity import grams
    signatures=set()
    seen=[[],[]]
    # Balance reductions. Reject degeneracies such as aggregating always-zero bytes.
    order=list(itertools.product(range(10,20),range(len(PROJECT))))
    for n,(name,task,body,fn) in enumerate(STATS):
        rng.shuffle(order)
        count=0
        for f,p in order:
            main,c1,select=FILTERS[f]
            second,c2,pick=FILTERS[(f+3*p+7*n)%10]
            if (n+p)%3==0:
                cond=f'({c1}) && !({c2})'
                group=f'{main} excluding {second}'
                pred=lambda e:select(e) and not pick(e)
            else:
                cond=f'({c1}) || ({c2})'
                group=f'the union of {main} and {second}, counting each row once'
                pred=lambda e:select(e) or pick(e)
            unit,expr,measure=PROJECT[p]
            def oracle(events,negate):
                data=[measure(e) for e in events if bool(pred(e))!=negate]
                return fn(data) if data else None
            sig=tuple(oracle(e,False) for e in probes)
            if sig in signatures or len(set(sig)-{None})<3 or any(all(pred(e)==func(e) for es in probes for e in es) for func in (select,pick)):continue
            if all(v==oracle(e,True) for v,e in zip(sig,probes)):continue
            signatures.add(sig)
            # Assignments contain data semantics, never testcase IDs.
            q=(f'Implement {name}(events: &[Event]) -> Option<u128> for our Rust 2024 telemetry service. '
               f'Select {group}. Measure {unit} per record. Report the {task}. '
               'Empty or overflow yields None. '
               'Given Event with u32 status, elapsed (ms), sent, received and attempt.')
            mut='mut ' if 'values.next()' in body or 'values.position(' in body or 'values.try_fold(' in body else ''
            code=f"""pub fn {name}(events: &[Event]) -> Option<u128> {{
    let {mut}values = events.iter().filter(|e| {cond}).map(|e| {expr});
    {body}
}}"""
            fault=code.replace('filter(|e| '+cond+')','filter(|e| !('+cond+'))')
            expected=','.join('None' if x is None else f'Some({x}_u128)' for x in sig)
            check=f'for (sample,want) in super::samples().iter().zip([{expected}]) {{ assert_eq!({name}(sample),want); }}'
            forms=[grams(s) for s in (q,code)]
            if any(9*len(x&y)>=4*(len(x)+len(y)) for x,group in zip(forms,seen) for y in group):
                continue
            for j,g in enumerate(forms):seen[j].append(g)
            yield q,code,fault,check,sig,EVENT
            count+=1
            if count==16:break
        if count!=16:raise ValueError(name)
    return probes

def service_inputs():
    gen=metrics_cases()
    while True:
        try:next(gen)
        except StopIteration as stop:
            def event(e):
                return 'Event{status:%d,elapsed:%d,sent:%d,received:%d,attempt:%d}'%tuple(e)
            return EVENT+'\nfn samples()->Vec<Vec<Event>>{vec!['+','.join('vec!['+','.join(map(event,events))+']' for events in stop.value)+']}'

# The 17 image-space channels are measured along a directed polyline in pixel coordinates.
AXES=[
 ('absolute horizontal travel','dx.abs()',lambda x,y:abs(x)),('vertical distance','dy.abs()',lambda x,y:abs(y)),
 ('length','dx.hypot(dy)',math.hypot),('squared distance','dx*dx + dy*dy',lambda x,y:x*x+y*y),
 ('taxicab distance','dx.abs() + dy.abs()',lambda x,y:abs(x)+abs(y)),
 ('Chebyshev distance','dx.abs().max(dy.abs())',lambda x,y:max(abs(x),abs(y))),
 ('rightward displacement only','dx.max(0.0)',lambda x,y:max(0,x)),('upward pixel movement (negative y)','(-dy).max(0.0)',lambda x,y:max(0,-y)),
 ('projection magnitude onto the 45 degree diagonal','(dx+dy).abs() / std::f64::consts::SQRT_2',lambda x,y:abs(x+y)/math.sqrt(2)),
 ('area of the axis-aligned bounding rectangle','(dx*dy).abs()',lambda x,y:abs(x*y)),
 ('distance to the diagonal axis in displacement space','(dx-dy).abs() / std::f64::consts::SQRT_2',lambda x,y:abs(x-y)/math.sqrt(2)),
 ('angle to the positive horizontal axis in [0,pi], with zero for a point','if dx == 0.0 && dy == 0.0 { 0.0 } else { dy.abs().atan2(dx) }',lambda x,y:math.atan2(abs(y),x)),
 ('horizontal displacement magnitude plus twice the vertical magnitude','dx.abs() + 2.0*dy.abs()',lambda x,y:abs(x)+2*abs(y)),
 ('sum of distances rendered in a 2x horizontal and 1x vertical grid (Euclidean norm)','(2.0*dx).hypot(dy)',lambda x,y:math.hypot(2*x,y)),
 ('maximum diagonal and cardinal weighted distance, defined as max(|dx|,|dy|) + min(|dx|,|dy|)/2',
  'dx.abs().max(dy.abs()) + 0.5*dx.abs().min(dy.abs())',lambda x,y:max(abs(x),abs(y))+.5*min(abs(x),abs(y))),
 ('horizontal contribution to the absolute L1 motion (fraction, stationary means zero)',
  'if dx == 0.0 && dy == 0.0 { 0.0 } else { dx.abs() / (dx.abs()+dy.abs()) }',lambda x,y:abs(x)/(abs(x)+abs(y)) if x or y else 0),
 ('absolute vertical-horizontal imbalance','(dx.abs()-dy.abs()).abs()',lambda x,y:abs(abs(x)-abs(y)))]
ROLLUPS=[
 ('arc_total','sum over the path','steps.sum()',sum),
 ('jitter','total absolute change from one segment value to the next',
  'steps.scan(None, |prev, n| { let old = prev.replace(n).unwrap_or(n); Some((n-old).abs()) }).sum()',lambda x:sum(abs(a-b) for a,b in zip(x,x[1:]))),
 ('recent','causal smoothing from zero, keeping 75% of the previous output each step',
  'steps.fold(0.0, |prior, x| 0.75*prior + 0.25*x)',lambda x:sum(v*.25*.75**i for i,v in enumerate(reversed(x)))),
 ('tail','sum of the two most recent segment values','steps.rev().take(2).sum()',lambda x:sum(x[-2:])),
 ('max_step','single largest segment value','steps.fold(0.0, f64::max)',lambda x:max(x,default=0)),
 ('energy','sum of squares of the segment values','steps.map(|n| n*n).sum()',lambda x:sum(n*n for n in x)),
 ('mean_step','arithmetic mean across segments','steps.sum::<f64>() / points.len().saturating_sub(1).max(1) as f64',lambda x:sum(x)/max(1,len(x))),
 ('odd_strokes','total for alternate segments starting with the first','steps.step_by(2).sum()',lambda x:sum(x[::2])),
 ('growth','sum of strictly positive increases between adjacent segment values',
   'steps.scan(None, |prev, n| { let old = prev.replace(n).unwrap_or(n); Some((n-old).max(0.0)) }).sum()',lambda x:sum(max(0,b-a) for a,b in zip(x,x[1:])))]

def paths():
    samples=[[],[(1,1)],[(2,3),(2,3)],[(0,0),(-3,-4)],[(0,0),(3,2),(2,2),(4,7),(-3,-4)],[(4,6),(5,-4),(2,2),(-1,0),(4,1),(2,9)]]
    rng=random.Random(772)
    samples+=[[(rng.randint(-12,12),rng.randint(-12,12)) for _ in range(i)] for i in range(3,11)]
    policies=[
        ('Use all samples.','points.windows(2)',lambda x:list(zip(x,x[1:]))),
        ('Skip the startup segment.','points.windows(2).skip(1)',lambda x:list(zip(x[1:],x[2:]))),
        ('Process segments newest first, preserving each displacement direction.','points.windows(2).rev()',lambda x:list(zip(x,x[1:]))[::-1]),
        ('Process nonoverlapping pairs, dropping a trailing unpaired point.','points.chunks_exact(2)',lambda x:list(zip(x[::2],x[1::2]))),
        ('Limit the buffer to its first four segments.','points.windows(2).take(4)',lambda x:list(zip(x,x[1:]))[:4]),
        ('Use at most the last three segments in chronological order.','points.windows(2).rev().take(3).rev()',lambda x:list(zip(x,x[1:]))[-3:]),
        ('Discard the final segment while the pen is still moving.','points.windows(2).take(points.len().saturating_sub(2))',lambda x:list(zip(x,x[1:]))[:-1])]
    for (i,(axis,expr,measure)),(j,(name,summary,fn,reduce)) in itertools.product(enumerate(AXES),enumerate(ROLLUPS)):
        rule,stream,extract=policies[(i+3*j)%len(policies)]
        if (i,j)==(2,5):rule,stream,extract=policies[0]
        if name=='mean_step':fn='let count = steps.len();\n    steps.sum::<f64>() / count.max(1) as f64'
        if name=='tail' and 'last three' in rule:rule,stream,extract=policies[3]
        q=(f'{rule} Rust graphics helper `{name}(points: &[(f64,f64)]) -> f64`. For consecutive samples compute {axis}. '
           f'Compute {summary}. Finite pixels, empty result is zero.')
        if axis=='squared distance':q+=' Avoid the square root and retain units of square pixels.'
        defs='\n'.join(f'        let d{k} = pair[1].{i} - pair[0].{i};' for i,k in enumerate('xy') if 'd'+k in expr)
        code=f"""pub fn {name}(points: &[(f64,f64)]) -> f64 {{
    let steps = {stream}.map(|pair| {{
{defs}
        {expr}
    }});
    {fn}
}}"""
        checks=[]
        sig=[]
        for coords in samples:
            v=reduce([measure(b[0]-a[0],b[1]-a[1]) for a,b in extract(coords)])
            sig.append(round(v,8))
            points=','.join('(%d.0,%d.0)'%pt for pt in coords)
            checks.append(f'assert!(({name}(&[{points}])-({float(v)}_f64)).abs()<1e-8);')
        yield q,code,code.replace(stream,stream+'.take(0)'),''.join(checks),sig,''

def wasm(rid):
    i=int(rid.rsplit('_',1)[-1])
    op,expr,step=WINDOWS[i//6]
    transfer,scale,transform=FINISH[i%6]
    name='remap'
    rule,stream,oracle=[
      ('Keep the first adjacent pair and every other pair after it.','input.windows(2).step_by(2)',lambda x:list(zip(x[::2],x[1::2]))),
      ('Omit the first pair for warm-up.','input.windows(2).skip(1)',lambda x:list(zip(x,x[1:]))[1:]),
      ('Emit the last three results in reverse order.','input.windows(2).rev().take(3)',lambda x:list(zip(x,x[1:]))[::-1][:3]),
      ('Return all adjacent-pair results newest first.','input.windows(2).rev()',lambda x:list(zip(x,x[1:]))[::-1]),
      ('Ignore pairs containing an invalid source instead of coercing it.','input.windows(2).filter(|p| p.iter().all(|v| v.is_finite()))',lambda x:[p for j,p in enumerate(zip(x,x[1:])) if j not in (4,5,6)]),
      ('Skip the first two readings and use up to four results.','input.windows(2).skip(2).take(4)',lambda x:list(zip(x,x[1:]))[2:6]),
      ('Emit a maximum of five adjacent-pair samples.','input.windows(2).take(5)',lambda x:list(zip(x,x[1:]))[:5]),
      ('Omit the newest pair pending confirmation.','input.windows(2).take(input.len().saturating_sub(2))',lambda x:list(zip(x,x[1:]))[:-1])
    ][(i//6+3*i)%8]
    q=(f'In the Rust WASM animation pipeline, {op} for each successive pair of opacity samples. '
       f'Apply {transfer} to that value. Export remap(&[f64]) -> Vec<f64> via wasm_bindgen. '
       f'{rule} Clamp inputs to [0,1].'+('' if 'invalid' in rule else ' Nonfinite inputs map to zero.'))
    code=f"""use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn {name}(input: &[f64]) -> Vec<f64> {{
    let sample = |v:f64| if v.is_finite() {{ v.clamp(0.0,1.0) }} else {{ 0.0 }};
    {stream}.map(|p| {{
        let (a,b) = (sample(p[0]),sample(p[1]));
        let x = {expr};
        {scale}
    }})
        .collect()
}}"""
    probes=[0.,.13,.83,.5,1.,0.,0.,.9,.12345]
    sig=[transform(step(a,b)) for a,b in oracle(probes)]
    check='assert!(remap(&[1.]).is_empty());let got=remap(&[-1.,0.13,0.83,0.5,2.,f64::NAN,f64::INFINITY,0.9,0.12345]);assert_eq!(got.len(),'+str(len(sig))+');for (n,x) in got.into_iter().zip('+str([float(n) for n in sig])+'){ assert!((n-x).abs()<1e-8); }'
    return q,code,code.replace(stream,stream+'.take(0)'),check,sig,''


def exercise(wasm_ids):
    import re,shutil,subprocess,tempfile,json
    from pathlib import Path
    from v4_quality import ROOT
    from v4_workshop_gate import run
    results={}
    for kind,cases in [('metrics',list(metrics_cases())),('paths',list(paths())),('wasm',[wasm(k) for k in wasm_ids])]:
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            src=['#![forbid(unsafe_code)]']
            if kind=='metrics':src.append(service_inputs())
            modules=[]
            for i,(_,good,bad,checks,sig,shared) in enumerate(cases):
                for name,code in [('ok',good),('bad',bad)]:
                    if kind=='wasm':
                        # Keep the public export exactly as written in isolated wasm builds.
                        code=code.replace('use wasm_bindgen::prelude::*;','').replace('#[wasm_bindgen]','')
                    src.append(f"mod {name}{i} {{"+('use super::Event;' if shared else '')+
                               '\n'+code+'\n#[test] fn probe(){'+checks+'}\n}')
                if kind=='wasm':
                    proj=d/f'case{i}'
                    (proj/'src').mkdir(parents=True)
                    (proj/'src/lib.rs').write_text(good+'\n')
                    (proj/'Cargo.toml').write_text(f'[package]\nname="filter{i}"\nversion="0.1.0"\nedition="2024"\n[lib]\ncrate-type=["cdylib"]\n[dependencies]\nwasm-bindgen="=0.2.132"\n')
                    modules.append(proj.name)
            (d/'suite.rs').write_text('\n'.join(src))
            run(d,'rustc','--edition=2024','--test','-Dwarnings','suite.rs','-o','suite')
            p=subprocess.run([d/'suite','--test-threads=3'],capture_output=True,text=True,cwd=d,timeout=120)
            actual=dict(re.findall(r'^test ((?:ok|bad)\d+)::probe \.\.\. (\w+)$',p.stdout,re.M))
            want={f'{side}{i}':status for i in range(len(cases)) for side,status in [('ok','ok'),('bad','FAILED')]}
            if p.returncode!=101 or actual!=want:raise ValueError((kind,list(want.items()-actual.items())[:12],p.stdout[-400:]))
            signatures={tuple(v[4]) for v in cases}
            if len(signatures)!=len(cases):raise ValueError('Duplicated behavior '+kind)
            if kind=='wasm':
                (d/'Cargo.toml').write_text('[workspace]\nresolver="3"\nmembers='+json.dumps(modules))
                run(d,'cargo','generate-lockfile','--offline')
                run(d,'cargo','build','--workspace','--locked','--offline','--target-dir',str(d/'target'),'--target','wasm32-unknown-unknown')
            results[kind]=dict(passed=len(cases),caught=len(cases),distinct_vectors=len(signatures),
                scalar_checks=sum(len(v[4]) for v in cases))
            print(kind,results[kind],flush=True)
    return results

