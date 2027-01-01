"""New Rust contracts for deterministic text endpoints and WASM drawing tools."""
import json, tempfile, random, math, shutil, os
from pathlib import Path
from v4_patterns import require, ROOT, WEB, fence, digest, run, tag
from v4_patterns_fragments import pack
from v4_patterns_kernels import compose
from v4_capabilities import HEADERS, BODIES, HANDLER
from v4_capability_gate import HTTP_HARNESS
from v4_variety_numeric import AXES
POST=[
 ('prefix the number of UTF-8 bytes and a colon','format!("{}:{result}",result.len())',lambda s:f'{len(s.encode())}:{s}'),
 ('join Unicode scalars with a middle dot','result.chars().map(|c|c.to_string()).collect::<Vec<_>>().join("·")',lambda s:'·'.join(s)),
 ('return a JSON string using serde_json','serde_json::Value::String(result).to_string()',lambda s:json.dumps(s,ensure_ascii=False)),
 ('wrap the result as a one-element JSON array','serde_json::json!([result]).to_string()',lambda s:json.dumps([s],ensure_ascii=False)),
 ('append slash and the number of Unicode scalars','format!("{result}/{}",result.chars().count())',lambda s:f'{s}/{len(s)}'),
 ('return a JSON object with only a data field','serde_json::json!({"data":result}).to_string()',lambda s:json.dumps(dict(data=s),ensure_ascii=False,separators=(',',':'))),
 ('encode UTF-16 units as unsigned decimal values delimited by spaces','result.encode_utf16().map(|u|u.to_string()).collect::<Vec<_>>().join(" ")',lambda s:' '.join(str(a+256*b) for a,b in zip(s.encode("utf-16-le")[::2],s.encode("utf-16-le")[1::2]))),
 ('append an LF only if missing','if result.ends_with(\'\\n\') {result} else {result+"\\n"}',lambda s:s if s.endswith('\n') else s+'\n'),
 ('return the sum of its UTF-8 bytes as a decimal string','result.bytes().map(u64::from).sum::<u64>().to_string()',lambda s:str(sum(s.encode()))),
 ('repeat the text for a mirrored preview, separated by a vertical bar with the second copy reversed by Unicode scalar','format!("{result}|{}",result.chars().rev().collect::<String>())',lambda s:s+'|'+s[::-1])]
def handlers():
    seen=set()
    for (header,rule,expr,yes,no),(task,code,src,want),(rep,fmt,fn) in compose((HEADERS,BODIES,POST),410):
        expected=fn(want)
        if (header,src,expected) in seen:continue
        seen.add((header,src,expected))
        msg=(f'Rust 2024 Axum. Implement async handle(headers:HeaderMap,body:Bytes)->Response. '
             f'Require {header} with {rule} else 412. Next reject invalid UTF-8 with 400. In the body {task}, then {rep}. '
             f'Respond with the resulting text and status 200. Input {json.dumps(src,ensure_ascii=False)} should give {json.dumps(expected,ensure_ascii=False)}.')
        good=HANDLER.replace('HEADER',json.dumps(header)).replace('RULE',expr).replace('PROJECT',code)
        good=good.replace('(StatusCode::OK,result)',f'let final_text={fmt};\n    (StatusCode::OK,final_text)')
        bad=good.replace('if !valid','if valid')
        yield msg,good,bad,dict(header=header,valid=yes,invalid=no,source=src,want=expected)

AXIS=[
 ('quadratic bloom','d*d',lambda d:d*d),
 ('soft knee at unit length','d/(1.0+d)',lambda d:d/(1+d)),
 ('fourth root','d.sqrt().sqrt()',lambda d:math.sqrt(math.sqrt(d))),
 ('distance from one','(d-1.0).abs()',lambda d:abs(d-1)),
 ('line width of 1 plus logarithmic intensity','d.ln_1p()+1.0',lambda d:1+math.log1p(d)),
 ('opacity exp(-d)','(-d).exp()',lambda d:math.exp(-d)),
 ('circular ease-in after clamping to [0,1]','1.0-(1.0-d.min(1.0).powi(2)).sqrt()',lambda d:1-math.sqrt(1-min(d,1)**2)),
 ('complementary square falloff','1.0/(1.0+d*d)',lambda d:1/(1+d*d)),
 ('quarter step quantization rounded down','(d*4.0).floor()/4.0',lambda d:math.floor(d*4)/4)]
FRAMES=[
 ('horizontal mirror','(-x,y)',lambda x,y:(-x,y)),
 ('rotate clockwise by a quarter turn in y-up space','(y,-x)',lambda x,y:(y,-x)),
 ('stretch by two horizontally and halve y','(x*2.0,y/2.0)',lambda x,y:(2*x,y/2)),
 ('skew x by half y','(x+y/2.0,y)',lambda x,y:(x+y/2,y)),
 ('map to isometric screen space','(x-y,(x+y)*0.5)',lambda x,y:(x-y,(x+y)/2)),
 ('clip the components to [-1,1]','(x.clamp(-1.0,1.0),y.clamp(-1.0,1.0))',lambda x,y:(max(-1,min(x,1)),max(-1,min(y,1)))),
 ('preserve both coordinates','(x,y)',lambda x,y:(x,y))]
def paths():
    data=[[],[1.0],[0.,0.,0.,0.],[.2,-.7,-1.2,1.,0.,-.5,9.],[-2.,3.,4.,-1.,.75,1.,1.,1.,1.,4.]]
    seen=set()
    for (policy,project,transform),(desc,metric,measure),(transfer,expr,fn) in compose((FRAMES,AXES,AXIS),428):
        def oracle(items):
            points=[transform(x,y) for x,y in zip(items[::2],items[1::2])]
            return [float(round(fn(measure(c-a,d-b)),10)) for (a,b),(c,d) in zip(points,points[1:])]
        outputs=[oracle(p) for p in data]
        if digest(outputs) in seen or len(set(sum(outputs,[])))<4:continue
        seen.add(digest(outputs))
        dx='let dx = b.0 - a.0;' if 'dx' in metric else ''
        dy='let dy = b.1 - a.1;' if 'dy' in metric else ''
        q=(f'Rust WASM drawing pipeline. Export stroke(&[f64]) -> Vec<f64> using wasm_bindgen. '
           f'Accept a flat xy buffer with finite coordinates in [-16,16], ignoring a trailing unmatched coordinate. '
           f'For each point {policy} ({project}). For successive transformed pairs take the {desc} as d. '
           f'Return one value per segment using {transfer} ({expr}).')
        good=f"""use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn stroke(buffer:&[f64])->Vec<f64> {{
    let points: Vec<_> = buffer.chunks_exact(2).map(|p| {{
        let (x,y)=(p[0],p[1]);
        {project}
    }}).collect();
    points.windows(2).map(|w| {{
        let (a,b)=(w[0],w[1]);
        {dx} {dy}
        let d={metric};
        {expr}
    }}).collect()
}}"""
        bad=good.replace('points.windows(2)','points.windows(2).skip(1)')
        yield q,good,bad,dict(inputs=data,outputs=outputs)

def fill(order,gate,fresh,ledger):
    pools={'wasm':enumerate(paths()),'axum':enumerate(handlers())}
    all_cases=[]
    for r in order:
        kind='wasm' if '```toml' in str(r) or tag(r)=='refit_rust_path_geometry' else 'axum'
        for index,(q,good,bad,test) in pools[kind]:
            for variant in ('standalone','body'):
                def serialize(code):
                    if variant=='standalone':return fence('rust',code)
                    body=code.split('{\n',1)[1][:-2]
                    require(good.split('{\n',1)[0]+'{\n'+body+'\n}'==code,'Rust assembly')
                    return fence('rust',body)
                prompt=q if variant=='standalone' else q+' Return only the function body. The host provides\n'+fence('rust',good.split('{\n',1)[0]+'{\n    // missing body\n}')
                new=pack(r,prompt,serialize(good),serialize(bad),kind+'_rust')
                if gate.accept(new):
                    fresh[r['id']]=new
                    ledger[r['id']]=dict(kind=kind,index=index,variant=variant,source=digest(good),oracle=digest(test))
                    all_cases.append((kind,good,bad,test))
                    break
            if r['id'] in fresh:break
        require(r['id'] in fresh,'Rust coverage')
    return all_cases

def exercise(cases):
    counts={}
    for kind in ['axum','wasm']:
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            canon=WEB.parent/('rust_2024_canon' if kind=='axum' else 'wasm32_canon')
            for file in ['Cargo.toml','Cargo.lock']:shutil.copyfile(canon/file,d/file)
            src=d/'src';src.mkdir()
            env=dict(os.environ,CARGO_INCREMENTAL='0')
            mods=[];checks=[];tests=[]
            for k,good,bad,test in cases:
                if k!=kind:continue
                i=len(tests);tests.append(test)
                for side,code in [('g',good),('b',bad)]:
                    name=side+str(i)
                    if kind=='wasm':
                        # One exported symbol per independent cdylib. Native probes use the identical function.
                        code=code.replace('use wasm_bindgen::prelude::*;','').replace('#[wasm_bindgen]','')
                    (src/(name+'.rs')).write_text(code)
                    mods.append('mod '+name+';')
                if kind=='axum':
                    checks.append(f'(|h,b| Box::pin(g{i}::handle(h,b)),|h,b| Box::pin(b{i}::handle(h,b)))')
                else:
                    proj=d/f'w{i}'
                    (proj/'src').mkdir(parents=True)
                    (proj/'src/lib.rs').write_text(good)
                    (proj/'Cargo.toml').write_text(f'[package]\nname="stroke{i}"\nversion="0.1.0"\nedition="2024"\n[lib]\ncrate-type=["cdylib"]\n[dependencies]\nwasm-bindgen="=0.2.132"')
                    for inp,out in zip(test['inputs'],test['outputs']):
                        checks.append(f'let got=g{i}::stroke(&{inp}); let want:&[f64]=&{out}; assert_eq!(got.len(),want.len()); assert!(got.iter().zip(want.iter()).all(|(a,b)|(a-b).abs()<1e-7));')
                        if out:checks.append(f'assert_ne!(b{i}::stroke(&{inp}).len(),want.len());')
            if not tests:raise ValueError(kind)
            if kind=='axum':
                (src/'cases.json').write_text(json.dumps(tests))
                (src/'lib.rs').write_text(HTTP_HARNESS.replace('MODS','\n'.join(mods)).replace('ALL',',\n'.join(checks)))
                log=run(d,'cargo','test','--lib','--offline','--locked',env=env,timeout=500)
                require('test compare_http ... ok' in log,'Axum tests')
            else:
                (src/'probe.rs').write_text('\n'.join(mods)+'\nfn main(){\n'+'\n'.join(checks)+'\n}')
                run(d,'rustc','--edition=2024','-Dwarnings','src/probe.rs','-o','probe')
                run(d,d/'probe')
                (d/'Cargo.toml').write_text('[workspace]\nresolver="3"\nmembers='+json.dumps(['w'+str(n) for n in range(len(tests))]))
                run(d,'cargo','generate-lockfile','--offline')
                run(d,'cargo','build','--target','wasm32-unknown-unknown','--offline','--locked',env=env,timeout=300)
            counts[kind]=dict(checked=len(tests),caught=len(tests),probes=len(tests)*(14 if kind=='axum' else 5))
    return counts
