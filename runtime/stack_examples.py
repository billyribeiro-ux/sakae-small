"""One local demonstration chosen strictly from locked SFT train examples by visible query tokens."""
import collections, functools, hashlib, json, math, re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/sakae_mini_v4_apex"
WEB="motion_gsap_lenis"
DB="drizzle_sk37"
GPU="webgpu_shaders_wasm"

def terms(text):
    return set(re.findall(r'[$a-z_][\w$]*(?:[.][a-z_$]\w*)?',text.lower()))

def candidates(path,receipt,*,ready=False):
    payload=path.read_bytes()
    if hashlib.sha256(payload).hexdigest()!=receipt['train_sha256']:
        raise ValueError('Unsealed demonstration source')
    for line in payload.splitlines():
        r=json.loads(line)
        authored=ready and r.get('id','').startswith('ready_') and r['id'].endswith('_implement')
        if r.get('tools') or (r.get('images') and not authored) or r.get('skip_first_n_assistant_turns'):continue
        turns=[m for m in r['messages'] if m['role']!='system']
        if [m['role'] for m in turns]!=['user','assistant']:continue
        q,a=(m['content'] for m in turns)
        if authored and isinstance(q,list):
            q=next(t['text'] for t in q if t['type']=='text').split(' Match the composition')[0]
        if not isinstance(q,str) or not isinstance(a,str) or len(q)>(2400 if authored else 1100):continue
        a=a.split('</think>')[-1]
        fences=re.findall(r'\x60{3}(\S*)[ \t]*\n(.*?)\x60{3}',a,re.S)
        if len(fences)!=1:continue
        lang,code=fences[0]
        if len(code)>(6200 if authored else 4500) or len(code)<160:continue
        if lang=='svelte' and ('$props' in code or authored) and '<script' in code:
            track=WEB
        elif lang in ('ts','typescript') and re.search('drizzle-orm|@sveltejs/kit|vite-plus',code):
            track=DB
        elif (lang in ('glsl','wgsl') or (lang in ('rust','rs') and 'wasm_bindgen' in code)
                or (lang in ('ts','typescript','svelte') and re.search('three|WebGL|GPUDevice',code))):
            track=GPU
        else:continue
        if re.search(r'<\|(?:im_|endof)|<tool_call>|<think>',q+code):continue
        if track==WEB and re.search('WebGL|three/|getContext|GPUDevice',code):
            yield GPU,r['id'],q,chr(96)*3+lang+'\n'+code+chr(96)*3,terms(q),terms(code)
        yield track,r['id'],q,chr(96)*3+lang+'\n'+code+chr(96)*3,terms(q),terms(code)

@functools.lru_cache(maxsize=2)
def bank(track,ready=False):
    source=DATA.with_name('sakae_mini_v4_ready') if ready else DATA
    receipt=json.loads((source/'V4_APEX_CORPUS_RECEIPT.json').read_text())
    rows=[x for x in candidates(source/'sft_train.jsonl',receipt,ready=ready) if x[0]==track]
    counts=collections.Counter(t for r in rows for t in r[-2]|r[-1])
    return rows,{t:math.log((len(rows)+1)/(freq+0.5))+0.15 for t,freq in counts.items()}

def augment(track,messages,*,ready=False):
    if track not in (WEB,DB,GPU) or [m['role'] for m in messages] not in (['user'],['system','user']):
        return None,list(messages)
    q=messages[-1]['content']
    if not isinstance(q,str):return None,list(messages)
    rows,weights=bank(track,ready)
    words=terms(q)
    if track==GPU:
        if 'svelte' in q.lower():langs={'svelte'}
        elif 'wasm' in q.lower():langs={'rs','rust'}
        elif 'glsl' in words:langs={'glsl'}
        elif 'wgsl' in words and 'typescript' not in words:langs={'wgsl'}
        else:langs={'ts','typescript'}
        rows=[r for r in rows if r[3].splitlines()[0][3:] in langs]
    def score(r):
        score=sum(weights[t]*((1 if t in r[-2] else 0)+1.6*(t in r[-1]))
                   for t in sorted(words & (r[-2]|r[-1]))) / (1+len(r[3])/10000)
        if ready:
            for signal in (r'(?:startviewtransition|view transition)',r'\blenis\b',r'flip[. ](?:getstate|from)|gsap flip',
                           r'\b(?:tsl|three/tsl)\b',r'\bwebgl2\b',r'instanced(?:mesh)?',r'shared (?:geometry|resources)',
                           r'\bif-match\b',r'\bformdata\b|\bform action\b',r'\boutbox\b',r'\b(?:etag|cursor)\b'):
                if re.search(signal,q,re.I):
                    score+=14 if re.search(signal,r[2]+' '+r[3],re.I) else -5
        return score
    hits=sorted((r for r in rows if terms(r[2])!=words),key=score,reverse=True)
    if not hits or score(hits[0])<4:return None,list(messages)
    _,key,request,response,_,_=hits[0]
    return key,[*messages[:-1],dict(role='user',content=request),
                dict(role='assistant',content=response),messages[-1]]
