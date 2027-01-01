"""Resolve official package metadata for the V4 stack as of 2026-12-31 (UTC)."""
import json, re, gzip, time, tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DAY = '2026-12-31'
def fetch(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={'User-Agent':'sakae-mini-version-audit/1.0', 'Accept-Encoding':'gzip'})
            with urlopen(req,timeout=40) as res:
                data = res.read()
                return gzip.decompress(data) if res.headers.get('Content-Encoding')=='gzip' else data
        except OSError:
            if attempt==2:raise
            time.sleep(attempt+1)

def lookup(pair):
    kind,name = pair
    url = {'npm':'https://registry.npmjs.org/'+quote(name,safe='@'),
           'pypi':f'https://pypi.org/pypi/{name}/json',
           'cargo':f'https://crates.io/api/v1/crates/{name}',
           'runtime':{'node':'https://nodejs.org/dist/index.json','rust':'https://static.rust-lang.org/dist/channel-rust-stable.toml'}.get(name)}[kind]
    try:
        raw=fetch(url)
        if kind=='runtime' and name=='rust':
            obj=tomllib.loads(raw.decode())
            items=[(obj['pkg']['rust']['version'].split()[0],obj['date'])]
        else:
            obj=json.loads(raw)
            if kind=='runtime':
                items=[(x['version'][1:],x['date']) for x in obj if x['lts']]
            elif kind=='npm':
                items=[(v,t) for v,t in obj['time'].items() if v in obj['versions'] and not obj['versions'][v].get('deprecated')]
            elif kind=='cargo':
                items=[(x['num'],x['created_at']) for x in obj['versions'] if not x['yanked']]
            else:
                items=[(v,min(x['upload_time_iso_8601'] for x in arr if not x['yanked'])) for v,arr in obj['releases'].items() if any(not x['yanked'] for x in arr)]
        eligible=[(v,t) for v,t in items if t[:10]<=DAY and re.fullmatch(r'\d+(\.\d+){1,3}',v)]
        v,t=max(eligible,key=lambda x:tuple(map(int,x[0].split('.'))))
        return {'version':v,'published':t,'source':url}
    except Exception as exc:
        return {'source':url,'error':str(exc)[:180]}

def main():
    pkgs={'npm':sorted(set(json.loads((ROOT/'SAKAE_LOCK_2026_12_14.json').read_text())['pnpm_pinned_versions'])|set('pnpm playwright axe-core svelte-check @sveltejs/ts-content-mapper @types/three @webgpu/glslang'.split())),
          'pypi':'transformers torch torchvision peft accelerate safetensors pillow sentencepiece hf-transfer flash-linear-attention fla-core numpy mlx mlx-lm mlx-vlm pytest ruff tokenizers huggingface-hub uv'.split(),
          'cargo':sorted(set().union(*(tomllib.loads(p.read_text())['dependencies'] for p in (ROOT/'toolchains/v4').glob('*_canon/Cargo.toml')))),
          'runtime':['node','rust']}
    result={'cutoff':DAY,'checked_utc':datetime.now(timezone.utc).isoformat(),'policy':'Highest stable non-yanked/non-deprecated release published by cutoff, Node LTS.'}
    for kind,names in pkgs.items():
        with ThreadPoolExecutor(1 if kind=='cargo' else 5) as pool:
            result[kind]=dict(zip(names,pool.map(lookup,[(kind,n) for n in names])))
        print(kind,{k:v.get('version',v.get('error')) for k,v in result[kind].items()},flush=True)
    (ROOT/'reports/v4_registry_versions.json').write_text(json.dumps(result,indent=2)+'\n')
    if any('error' in v for k in pkgs for v in result[k].values()):raise SystemExit(1)

if __name__=='__main__':main()
