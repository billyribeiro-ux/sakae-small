"""Standalone CUDA inference, receiving only public token batches and sampler settings."""
import sys,json,time,hashlib,os
from pathlib import Path
import torch,transformers
from transformers import AutoModelForImageTextToText,AutoTokenizer,GenerationConfig,LogitsProcessor

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def send(**fields):
    print('V6 '+json.dumps(fields,ensure_ascii=False,allow_nan=False),flush=True)


class Repetition(LogitsProcessor):
    def __init__(self,penalty,width,initial):
        self.penalty,self.width,self.initial=penalty,width,initial

    def __call__(self,input_ids,scores):
        context=input_ids[:,max(self.initial,input_ids.shape[-1]-self.width):]
        if context.numel():
            selected=scores.gather(1,context)
            scores.scatter_(1,context,torch.where(selected<0,selected*self.penalty,selected/self.penalty))
        return scores


class Answers:
    def __init__(self,tok,ids,stop,cap):
        self.tok=tok
        self.ids=ids
        self.stop=stop
        self.cap=cap
        self.buf=[[] for _ in ids]
        self.done=set()
        self.step=0

    def put(self,value):
        if value.ndim==2:
            for seq,expected in zip(value.tolist(),self.ids,strict=True):
                if seq[-len(expected):]!=expected:raise ValueError('prefill drift')
            return
        self.step+=1
        for i,t in enumerate(value.tolist()):
            if i in self.done:continue
            buf=self.buf[i]
            if t not in self.stop:buf.append(t)
            if t in self.stop or len(buf)==self.cap:
                self.done.add(i)
                decoded=self.tok.decode(buf,skip_special_tokens=False,clean_up_tokenization_spaces=False)
                _,boundary,final=decoded.partition('</think>')
                send(event='answer',index=i,prompt=digest(self.ids[i]),sequence=digest(buf),tokens=len(buf),
                     text=final if boundary else '',finish='stop' if t in self.stop else 'length')
        if self.step%512==0:send(event='progress',steps=self.step,done=len(self.done))

    def end(self):
        if len(self.done)!=len(self.ids):raise ValueError('missing answers')


@torch.inference_mode()
def run(model,tok,packet):
    ids=packet['inputs']
    cfg=packet['settings']
    if digest(ids)!=packet['digest']:raise ValueError('bad packet')
    torch.manual_seed(cfg['seed'])
    start=time.monotonic()
    n=max(map(len,ids))
    pad=tok.pad_token_id
    stops=list(set([tok.eos_token_id,tok.convert_tokens_to_ids('<|im_end|>'),tok.convert_tokens_to_ids('<|endoftext|>')]))
    x=torch.tensor([[pad]*(n-len(q))+q for q in ids],device=model.device)
    mask=torch.tensor([[0]*(n-len(q))+[1]*len(q) for q in ids],device=model.device)
    args=cfg['params']
    gen=GenerationConfig(do_sample=True,temperature=args['temp'],top_k=args['top_k'],top_p=args['top_p'],
                         max_new_tokens=cfg['cap'],use_cache=True,eos_token_id=stops,pad_token_id=pad)
    proc=Repetition(cfg['repeat']['repetition_penalty'],cfg['repeat']['repetition_context_size'],n)
    sink=Answers(tok,ids,stops,cfg['cap'])
    send(event='start',panel=cfg['panel'],packet=digest(packet),stops=stops)
    model.generate(input_ids=x,attention_mask=mask,generation_config=gen,logits_processor=[proc],streamer=sink)
    sink.end()
    send(event='done',elapsed=time.monotonic()-start,count=len(ids),peak=torch.cuda.max_memory_allocated() if model.device.type=="cuda" else 0)
    torch.cuda.empty_cache()


if __name__=='__main__':
    repo=json.loads(Path('reports/v4_gpu_cache.json').read_bytes())[0]
    path=Path(os.environ['HF_HUB_CACHE'])/('models--'+repo['repo'].replace('/','--'))/'snapshots'/repo['snapshot']
    name=torch.cuda.get_device_name()
    if 'A100' not in name or not torch.cuda.is_bf16_supported(including_emulation=False):raise RuntimeError('wrong GPU')
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
    model=AutoModelForImageTextToText.from_pretrained(path,device_map={'':'cuda:0'},local_files_only=True,
        dtype=torch.bfloat16,attn_implementation='sdpa')
    model.eval()
    if next(model.parameters()).dtype!=torch.bfloat16:raise ValueError('precision')
    send(event='ready',name=name,torch=torch.__version__,transformers=transformers.__version__,
         snapshot=repo['snapshot'],script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    for packet in json.loads(Path('requests.json').read_bytes()):
        run(model,tok,packet)
