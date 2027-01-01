"""Check the exact sampler and batched generation on a disposable tiny Qwen model."""
from base6 import *
import gpu6
sys.path.insert(0,str(ROOT/'tests'))
from test_v4_training import tiny
from decode6 import PARAMS,REPEAT,SEED
import torch


class Tokenizer:
    pad_token_id=0
    eos_token_id=127
    def convert_tokens_to_ids(self,value):return 127
    def decode(self,ids,**opts):return 'private</think>final'


def test_short_batch(monkeypatch):
    events=[]
    monkeypatch.setattr(gpu6,'send',lambda **kw:events.append(kw))
    ids=[[11,19,64],[92,52]]
    cfg=dict(seed=SEED,params=PARAMS,repeat=REPEAT,cap=8,panel='synthetic')
    gpu6.run(tiny().eval(),Tokenizer(),dict(settings=cfg,inputs=ids,digest=digest(ids)))
    assert events[-1]['event']=='done' and events[-1]['count']==2
    answers=[r for r in events if r['event']=='answer']
    assert len(answers)==2
    assert all(r['prompt']==digest(ids[r['index']]) and r['text']=='final' for r in answers)


def test_no_prompt_penalty():
    step=gpu6.Repetition(1.2,2,3)
    scores=torch.ones(1,5)
    assert torch.equal(step(torch.tensor([[1,2,3]]),scores),torch.ones(1,5))
    result=step(torch.tensor([[1,2,3,2,4,1]]),scores)
    assert result[0,1]<1 and result[0,4]<1 and result[0,2]==1
