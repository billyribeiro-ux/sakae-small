"""Behavioral checks for WASM rollouts. Do not run model output outside the RL sandbox."""
from pathlib import Path
import json,re,shutil,subprocess,tempfile,sys,os
from v4_quality import ROOT,fingerprint
from v4_tracks import EXTRA
import v4_wasm_contracts as paired
sys.path.insert(0,str(ROOT/'evals'))
import sakae_bench_200_grader as bench

CHECKS={
'dot_prod':[
 'F(&[1.,2.],&[1.]).is_nan()',
 'F(&[3.,2.],&[5.])==15. && F(&[3.],&[5.,2.])==15.',
 'F(&[1e8,1.,-1e8],&[1.;3])==1.',
 'F(&[f32::NAN,2.,3.],&[3.,4.,f32::INFINITY])==8.',
 'F(&[],&[1.])==0. && F(&[4.],&[3.])==12.',
 'F(&[1.;19],&[2.;19])==38.',
 'F(&[0.;4],&[1.;4])==0.',
 'F(&[3.,4.],&[3.,4.])==25.'],
'lerp_buf':[
 '{let mut z=[1.];F(&mut z,&[4.],1.25); z==[4.]}',
 '{let mut z=[3.,1.,4.];let n=F(&mut z,&[3.,3.,f32::NAN],0.5);n==1 && z==[3.,2.,4.]}',
 '{let mut z=[1.,3.];let n=F(&mut z,&[5.],1.);n==0 && z==[1.,3.]}',
 '{let mut z=[1.];F(&mut z,&[9.],0.125); z==[2.]}',
 '{let mut z=[1.,7.];F(&mut z,&[6.],1.);z==[6.,7.]}',
 '{let mut z=[1.];let n=F(&mut z,&[2.],f32::NAN);n==0 && z==[1.]}',
 '{let mut z=[-1e8];F(&mut z,&[0.5],1.);z==[0.5]}',
 '{let mut z=[-2.,2.];F(&mut z,&[2.,-2.],0.75);z==[1.,-1.]}'],
'clamp_rms':[
 'close(F(&[-3.,2.]),1.)',
 'close(F(&[0.5,f32::NAN,-0.5]),0.5)',
 'close(F(&[1e20,-1e20]),1e20)',
 'F(&[0.25,f32::INFINITY])==0.',
 'F(&[0.;7])==0.',
 'close(F(&[0.5;3]),0.5)',
 'close(F(&[0.,-1.,0.5]),(1.25_f32/3.).sqrt())',
 'close(F(&[0.,0.,0.,0.,1.]),(0.2_f32).sqrt())'],
'moving_avg':[
 'F(&[1.,3.,5.,7.],2)==[2.,4.,6.]',
 'F(&[1.,3.,5.],2)==[1.,2.,4.]',
 'F(&[1.,4.,7.],3)==[1.,2.,4.]',
 'F(&[1.,4.],3).is_empty()',
 '{let z=F(&[f32::NAN,f32::INFINITY,2.],2);z.ends_with(&[0.,2.])}',
 'F(&[1.,3.,5.,7.],3)==[2.,3.,5.,6.]',
 'F(&[1.,3.],0)==[1.,3.]',
 'F(&[1.,3.,5.],1)==[1.,3.,5.]']}
CORE={
 'dot_prod':'F(&[2.,-3.,4.],&[5.,2.,1.])==8. && F(&[],&[])==0.',
 'lerp_buf':'{let mut z=[0.,1.]; F(&mut z,&[4.,5.],0.25); z==[1.,2.]}',
 'clamp_rms':'F(&[])==0. && close(F(&[1.,0.]),0.5_f32.sqrt())',
 'moving_avg':'F(&[4.,-2.,5.],1)==[4.,-2.,5.]'}
SECONDARY={'dot_prod':{6,7},'lerp_buf':{3,7},'clamp_rms':{4,5,6},'moving_avg':{7}}
def contract(task):
    sub=task['subtrack']
    i=(int(task['id'].split('_')[2])-1)//4
    fn=task['required_substrings'][1]
    if not re.fullmatch('[a-z_]+w[0-9]{2}',fn) or not task['prompt'].endswith(EXTRA[sub][i]):
        raise ValueError('Unexpected WASM task')
    expr=('('+CORE[sub]+') && ('+CHECKS[sub][i]+')').replace('F(',fn+'(')
    source='''fn sakae_numeric_check()->bool {
        #[allow(dead_code)]
        fn close(a:f32,b:f32)->bool { a.is_finite() && (a-b).abs() <= b.abs()*1e-5+1e-6 }
        EXPR
    }'''.replace('EXPR',expr)
    return source,i in SECONDARY[sub]

def oracle(task):
    check,secondary=contract(task)
    if secondary!=(paired.number(task) in paired.APIS):raise ValueError('Mismatched secondary task')
    if secondary:
        check=check.rstrip()[:-1].rstrip()+' && ('+paired.predicate(task)+')\n    }'
    return check,secondary

def grade(raw,task,base):
    if not base['passed']:return base
    if os.environ.get('SAKAE_RUST_SANDBOX')!='1' or not sys.platform.startswith('linux'):
        raise RuntimeError('Only the Linux training sandbox may run generated Rust')
    return _grade_isolated(raw, task)


def grade_worker(raw, task, base):
    from v4_smoke_worker import require_isolation
    require_isolation()
    if not base['passed']:return base
    return _grade_isolated(raw, task)


def _grade_isolated(raw,task):
    code=bench.extract_code_block(raw,('rust','rs'))
    check,secondary=oracle(task)
    tests=check+'\n#[test] fn sakae_numeric_oracle(){assert!(sakae_numeric_check());}'
    with tempfile.TemporaryDirectory() as d:
        work=Path(d)
        (work/'src').mkdir()
        for f in ('Cargo.toml','Cargo.lock'):shutil.copyfile(bench.WASM_CANON/f,work/f)
        bench.rust_source(work,code+'\n'+tests)
        env=bench._rust_env()
        env['CARGO_TARGET_DIR']=str((bench.WASM_CANON/'target').resolve())
        if secondary and not paired.compile_exports(bench,work,env,task):
            return dict(passed=False,reward=-.25,reason='missing_wasm_api',details={})
        res=bench.run_cargo(['cargo','test','--offline','--locked','--lib','--','--exact','sakae_numeric_oracle'],
            cwd=work,env=env,capture_output=True,text=True,timeout=90)
        if res.returncode or 'test sakae_numeric_oracle ... ok' not in res.stdout:
            return dict(passed=False,reward=-.25,reason='numeric_regression',details={})
    return dict(passed=True,reward=1.,reason='numeric_witness_passed',
                details=dict(secondary_checked=secondary))

def controls(task):
    """Developer-owned fixtures for the numeric witness only, excluded from training."""
    sub=task['subtrack']
    i=(int(task['id'].split('_')[2])-1)//4
    name=task['required_substrings'][1]
    if sub=='dot_prod':
        signature='(a:&[f32],b:&[f32])->f32'
        body=('if a.len()!=b.len(){return f32::NAN;}' if i==0 else '')+'a.iter().zip(b).filter(|(x,y)|x.is_finite()&&y.is_finite()).map(|(&x,&y)|f64::from(x)*f64::from(y)).sum::<f64>() as f32'
        bad='0.'
    elif sub=='lerp_buf':
        signature='(a:&mut [f32],b:&[f32],alpha:f32)->usize'
        body=('if a.len()!=b.len(){return 0;}' if i==2 else '')+'''
          let mut n=0;
          let t=if alpha.is_nan(){0.}else{alpha.clamp(0.,1.)};
          for (x,y) in a.iter_mut().zip(b){
             if y.is_finite() { let next= *x*(1.-t)+ *y*t; if next!=*x { *x=next; n+=1; } }
          }
          n'''
        bad='0'
    elif sub=='clamp_rms':
        signature='(a:&[f32])->f32'
        body=('if a.iter().any(|v|!v.is_finite()){return 0.;}' if i==3 else '')+'''
          let mut n=0;
          let mut sum=0_f64;
          for &v in a.iter().filter(|v|v.is_finite()){
            let x=f64::from(VALUE);
            sum+=x*x;
            n+=1;
          }
          if n==0 {0.} else {(sum/f64::from(n)).sqrt() as f32}'''.replace('VALUE','v.clamp(-1.,1.)' if i==0 else 'v')
        bad='0.'
    else:
        signature='(a:&[f32],w:usize)->Vec<f32>'
        body='''if w==0{return a.to_vec();}
          fn mean(a:&[f32])->f32 {
              let valid:Vec<_>=a.iter().copied().filter(|x|x.is_finite()).collect();
              if valid.is_empty(){0.}else{valid.iter().sum::<f32>()/valid.len() as f32}
          }
          '''+{1:'(1..=a.len()).map(|i|mean(&a[i.saturating_sub(w)..i])).collect()',
          2:'let mut b=vec![a[0];w-1];b.extend(a);b.windows(w).map(mean).collect()',
          5:'(0..a.len()).map(|i|mean(&a[i.saturating_sub(w/2)..(i+w/2+1).min(a.len())])).collect()'}.get(i,'a.windows(w).map(mean).collect()')
        bad='vec![]'
    return ['fn '+name+signature+'{'+b+'}' for b in [body,bad]]

def verify_bindings(tasks,target):
    # Every variant computes the correct values. The latter two must still fail
    # export verification. Only developer-owned sources enter this local replay.
    env=bench._rust_env()
    env['CARGO_TARGET_DIR']=str(target.resolve())
    cases=[]
    for task in tasks:
        check,secondary=oracle(task)
        if not secondary:continue
        bind='#[wasm_bindgen::prelude::wasm_bindgen] '
        helper=paired.fixture(task)
        for i,second in enumerate([bind+helper,helper,bind+'pub fn decoy()->f32{1.}\n'+helper]):
            with tempfile.TemporaryDirectory() as folder:
                work=Path(folder)
                (work/'src').mkdir()
                for f in ('Cargo.toml','Cargo.lock'):shutil.copyfile(bench.WASM_CANON/f,work/f)
                code=bind+'pub '+controls(task)[0]+'\n'+second+'\n'+check
                bench.rust_source(work,code+'\n#[test] fn sakae_numeric_oracle(){assert!(sakae_numeric_check());}')
                if paired.compile_exports(bench,work,env,task)!=(i==0):raise ValueError(task['id'])
                res=bench.run_cargo(['cargo','test','--offline','--locked','--lib','--','--exact','sakae_numeric_oracle'],
                    cwd=work,env=env,capture_output=True,text=True,timeout=90)
                if res.returncode or 'test sakae_numeric_oracle ... ok' not in res.stdout:
                    raise ValueError('Invalid native fixture '+task['id']+res.stderr[-300:])
        cases.append(paired.name(task))
    return cases

def replay():
    bank=ROOT/'data/rlvr_v3_prompts.jsonl'
    import v4_arch_bank,hashlib
    active=v4_arch_bank.material()
    tasks=[r for r in map(json.loads,active.splitlines()) if r['track']=='wasm32']
    if len(tasks)!=32:raise ValueError('WASM coverage')
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)
        for f in ['Cargo.toml','Cargo.lock']:shutil.copyfile(bench.WASM_CANON/f,src/f)
        items=[]
        for i,t in enumerate(tasks):
            check,second=oracle(t)
            good,bad=controls(t)
            bind='#[wasm_bindgen::prelude::wasm_bindgen] '
            variants=[bind+'pub '+good,bad]
            if second:
                variants=[variants[0]+'\n'+bind+paired.fixture(t),bad+'\n'+paired.fixture(t),
                          good+'\n'+paired.fixture(t,True)]
            for k,code in enumerate(variants):
                key=f'w{i}_{k}'
                items.append('mod '+key+' {\n'+code+'\n'+check+
                    '\n#[wasm_bindgen::prelude::wasm_bindgen] pub fn '+key+'()->bool{sakae_numeric_check()}'+
                    '\n#[test] fn compare(){assert_eq!(sakae_numeric_check(),'+('true' if k==0 else 'false')+');}}')
        (src/'src').mkdir()
        (src/'src/lib.rs').write_text('#![forbid(unsafe_code)]\n'+'\n'.join(items))
        env=bench._rust_env()
        env['CARGO_TARGET_DIR']=str(src/'target')
        def run(cmd):
            p=subprocess.run(cmd,cwd=src,capture_output=True,text=True,env=env,timeout=180)
            if p.returncode:raise RuntimeError((p.stderr[:720]+p.stdout[-400:]))
            return p.stdout
        result=run(['cargo','test','--offline','--locked','--lib'])
        if '72 passed; 0 failed' not in result:raise ValueError(result[-500:])
        run(['cargo','build','--offline','--locked','--target','wasm32-unknown-unknown'])
        binary=Path(env['CARGO_TARGET_DIR'])/'wasm32-unknown-unknown/debug/sakae_wasm32_canon.wasm'
        api=paired.exports(binary)
        for t in tasks:
            if not paired.bound(api,t['required_substrings'][1]):raise ValueError(t['id'])
            if contract(t)[1] and not paired.bound(api,paired.name(t)):raise ValueError(t['id'])
        run(['node','-e',"""
const mod=new WebAssembly.Module(require('fs').readFileSync(process.argv[1]))
const imports={}
for (const item of WebAssembly.Module.imports(mod)){
 if(item.kind!=='function')throw Error(item.kind)
 ;(imports[item.module]??={})[item.name]=()=>{throw Error('unexpected foreign function '+item.name)}
}
const api=new WebAssembly.Instance(mod,imports).exports
for(let i=0;i<32;i++){
  for(let side=0;side<JSON.parse(process.argv[2])[i];side++){
    const prefix='w'+i+'_'+side
    const names=Object.keys(api).filter(n=>n===prefix||n.startsWith(prefix+'_'))
    if(names.length!==1 || api[names[0]]()!==Number(side===0))throw Error('wrong export '+prefix)
  }
}""",str(binary),json.dumps([2+int(contract(t)[1]) for t in tasks])])
        bindings=verify_bindings(tasks,src/'target')
        if len(set(bindings))!=8:raise ValueError('missing ABI controls')
        doc=dict(passed=True,bindings=bindings,bank=fingerprint(bank),source=fingerprint(Path(__file__)),native=72,wasm=72,
                 active=hashlib.sha256(active).hexdigest(),contracts=fingerprint(Path(paired.__file__)),
                 partial=[],secondary=[t['id'] for t in tasks if contract(t)[1]],binary=fingerprint(binary))
        print(doc)
        (ROOT/'reports/v4_numerics.json').write_text(json.dumps(doc,indent=2)+'\n')
if __name__=='__main__':replay()
