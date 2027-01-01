"""Active paired WASM APIs. Only the signatures and requirements go in the prompt."""
import os,re,stat

# Signature, behavioral requirement, independent checks, reference and plausible defect.
APIS={
14:('advance_w14(progress:f32)->f32',
    'Clamp progress to [0,1], advance one fixed 1/60 step (saturating at 1), then return the quadratic ease-out 1-(1-t)^2.',
    'close(F(-1.),119./3600.) && close(F(0.),119./3600.) && close(F(0.5),2759./3600.) && close(F(0.99),1.) && close(F(2.),1.)',
    'let t=(progress.clamp(0.,1.)+1./60.).min(1.); t*(2.-t)',
    'let t=progress.clamp(0.,1.); t*(2.-t)'),
19:('peak_w19(samples:&[f32])->f32',
    'Return the maximum absolute sample without clipping, or zero for an empty slice.',
    'F(&[])==0. && F(&[0.;9])==0. && F(&[-2.,0.2,1.])==2. && F(&[0.125])==0.125',
    'samples.iter().fold(0f32,|peak,x|peak.max(x.abs()))',
    'samples.iter().copied().fold(0f32,f32::max)'),
23:('ac_rms_w23(samples:&[f32])->f32',
    'Remove the arithmetic mean, then compute population RMS of the residuals. Return zero on empty input.',
    'F(&[])==0. && F(&[5.;3])==0. && close(F(&[1.,3.]),1.) && close(F(&[-2.,0.,2.]),(8f32/3.).sqrt())',
    'if samples.is_empty(){return 0.} let n=samples.len() as f64; let m=samples.iter().map(|&x|x as f64).sum::<f64>()/n; (samples.iter().map(|&x|(x as f64-m).powi(2)).sum::<f64>()/n).sqrt() as f32',
    'if samples.is_empty(){return 0.} (samples.iter().map(|x|x*x).sum::<f32>()/samples.len() as f32).sqrt()'),
25:('cosine_w25(a:&[f32],b:&[f32])->f32',
    'Use equal-length inputs and divide their dot product by the product of Euclidean norms. Empty inputs and either zero vector score zero.',
    'F(&[],&[])==0. && F(&[0.],&[3.])==0. && F(&[4.],&[0.])==0. && close(F(&[3.,4.],&[1.,0.]),0.6) && close(F(&[-2.],&[8.]),-1.) && F(&[1.,0.],&[0.,4.])==0.',
    'let denom=P(a,a).sqrt()*P(b,b).sqrt(); if denom==0.{0.}else{P(a,b)/denom}',
    'P(a,b)'),
27:('stereo_rms_w27(samples:&[f32])->Vec<f32>',
    'Return [left RMS, right RMS] for alternating left/right pairs. Drop the final orphan. With no complete pair return two zeros.',
    'F(&[])==[0.,0.] && F(&[9.])==[0.,0.] && F(&[-2.,4.,9.])==[2.,4.] && {let z=F(&[3.,-2.,4.,2.]); z.len()==2 && close(z[0],12.5f32.sqrt()) && close(z[1],2.)}',
    'let mut v=[0f64;2]; let n=samples.len()/2; for lr in samples.chunks_exact(2){for i in 0..2{v[i]+=(lr[i] as f64).powi(2);}} v.map(|x|(x/n.max(1) as f64).sqrt() as f32).to_vec()',
    'vec![P(samples),P(samples)]'),
29:('squared_length_w29(a:&[f32])->f32',
    'Return the sum of squares of all coordinates. The empty vector has squared length zero.',
    'F(&[])==0. && close(F(&[3.,4.]),25.) && close(F(&[-2.,0.5,1.]),5.25) && F(&[0.;5])==0.',
    'P(a,a)','P(a,a).sqrt()'),
30:('camera_w30(start:f32,end:f32,t:f32)->f32',
    'For one camera axis clamp t to [0,1], then interpolate from start to end using t*t*(3-2*t).',
    'F(3.,9.,-1.)==3. && F(3.,9.,2.)==9. && close(F(0.,8.,0.25),1.25) && close(F(8.,0.,0.75),1.25) && close(F(-5.,1.,0.5),-2.)',
    'let t=t.clamp(0.,1.); let w=t*t*(3.-2.*t); start*(1.-w)+end*w',
    'start+(end-start)*t.clamp(0.,1.)'),
32:('circular_w32(input:&[f32],window:usize)->Vec<f32>',
    'Preserve the length. Average the last min(window,length) points ending at each point, wrapping backwards. Window zero copies the input. Empty stays empty.',
    'F(&[],4).is_empty() && F(&[1.,4.],0)==[1.,4.] && F(&[1.,3.,7.],2)==[4.,2.,5.] && F(&[1.,5.],7)==[3.,3.] && F(&[-1.],1)==[-1.]',
    'let n=input.len();let w=window.min(n);if w==0{return input.to_vec()} (0..n).map(|i|(0..w).map(|j|input[(n+i-j)%n]).sum::<f32>()/w as f32).collect()',
    'if window==0{return input.to_vec()} input.windows(window).map(|s|s.iter().sum::<f32>()/window as f32).collect()')}
def number(task):
    return int(task['id'].split('_')[2])

def description(task):
    signature,spec,*_=APIS[number(task)]
    return 'For the second API use #[wasm_bindgen] pub fn '+signature+'. '+spec

def name(task):
    return APIS[number(task)][0].split('(')[0]

def predicate(task):
    if description(task) not in task['prompt']:raise ValueError('Missing secondary API contract')
    return APIS[number(task)][2].replace('F(',name(task)+'(')

def fixture(task,bad=False):
    signature,_,_,good,wrong=APIS[number(task)]
    return 'pub fn '+signature+'{'+(wrong if bad else good).replace('P(',task['required_substrings'][1]+'(')+'}'

def exports(path):
    """Read function names only. No instantiation of model output on the host."""
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size>32<<20:raise ValueError('invalid artifact')
        if f.read(8)!=b'\0asm\1\0\0\0':raise ValueError('invalid module')
        def uint():
            result=0
            for shift in range(0,35,7):
                b=f.read(1)
                if not b:raise ValueError('short section')
                result|=(b[0]&127)<<shift
                if b[0]<128:return result
            raise ValueError('invalid u32')
        while section:=f.read(1):
            length=uint()
            end=f.tell()+length
            if end>info.st_size:raise ValueError('invalid section')
            if section!=b'\x07':
                f.seek(end)
                continue
            names=set()
            for _ in range(uint()):
                size=uint()
                if size>65536:raise ValueError('oversized name')
                key=f.read(size).decode()
                if f.read(1)==b'\0':names.add(key)
                uint()
            if f.tell()!=end:raise ValueError('invalid exports')
            return names
    return set()

def bound(names,fn):
    # The pinned wasm-bindgen emits the same suffix for the ABI and descriptor.
    return any(re.fullmatch(re.escape(fn)+r'_[0-9a-f]{16}',s) and '__wbindgen_describe_'+s in names for s in names)

def compile_exports(bench,work,env,task):
    manifest=work/'Cargo.toml'
    manifest.write_text(manifest.read_text().replace('["cdylib", "rlib"]','["cdylib"]'))
    # Distinct output paths keep Cargo from recycling a previous /work result.
    artifact=work.name+'.wasm'
    destination='/work' if os.environ.get('SAKAE_RUST_SANDBOX')=='1' else str(work.resolve())
    command=['cargo','rustc','--offline','--locked','--lib','--target','wasm32-unknown-unknown',
             '--','--emit=link='+destination+'/'+artifact]
    result=bench.run_cargo(command,cwd=work,env=env,capture_output=True,text=True,timeout=90)
    if result.returncode:return False
    try:
        names=exports(work/artifact)
    except (OSError,ValueError):
        return False
    return all(bound(names,n) for n in (task['required_substrings'][1],name(task)))

