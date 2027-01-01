"""Fetch only public files from the fixed training snapshot. Verify every byte before use."""
from pathlib import Path
import concurrent.futures,hashlib,json,subprocess,sys
root=Path(__file__).resolve().parents[2]
pin=json.loads((root/'reports/v4_gpu_cache.json').read_bytes())[0]
assert pin['repo']=='Qwen/Qwen3.5-9B' and pin['snapshot']=='c202236235762e1c871ad0ccb60c8ee5ba337b9a'
folder=Path(sys.argv[1])/'model'
folder.mkdir(exist_ok=True)
def get(k):
    n,h=pin['files'][k]
    assert Path(k).name==k
    p=folder/k
    tmp=p.with_suffix(p.suffix+'.part')
    if not p.exists():
        url='https://huggingface.co/'+pin['repo']+'/resolve/'+pin['snapshot']+'/'+k
        subprocess.run(['curl','--disable','--proto','=https','-fLsS','--retry','4','--retry-delay','2','-o',tmp,url],check=True)
    f=p if p.exists() else tmp
    with f.open('rb') as b:
        if f.stat().st_size!=n or hashlib.file_digest(b,'sha256').hexdigest()!=h:raise ValueError(k)
    if f!=p:tmp.replace(p)
    print(k,n,'verified',flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(get,[k for k in pin['files'] if not k.endswith('.safetensors')]))

