"""Offline readiness invariants. No model download, inference or CUDA."""
import policy8 as policy
import stages
from browser import regress
from dataset8 import *
def verify():
    c=read(REPORT/'controls.json')
    need(c['stats']==dict(runs=245,frames=1286) and len(c['controls'])==31 and
         all(a['passed'] and not b['passed'] and a['valid'] and b['valid'] for a,b in c['controls'].values()),'controls')
    regress()
    s,p=delta()
    need([sum(x['pillar']==k for x in s) for k in ('motion','3d')]==[8,8] and len(p)==15,'coverage')
    need(len(policy.request_packet()['inputs'])==38 and read(policy.base6.REPORT/'fresh.json')['total']['passed']==12,'historical baseline')
    need(stages.stages('--smoke-only')==() and stages.stages('--train')==('sft','dpo','rl'),'mode')
    from v4_practice import BATCHES
    from v4_repair_integration import parent_bytes,build
    from v4_kinetic import rows as kinetic
    from v4_practice import verified
    from base6 import ADD as visual
    from shared import ADD
    raw=(DATA/SFT).read_bytes()
    parent=parent_bytes(raw)
    cases=build(parent)[0]+kinetic()+verified()[0]+rows(ADD/'sft_additions.jsonl')+rows(visual/'sft_additions.jsonl')+prev.delta()[0]+s
    need(cases==list(map(json.loads,raw[len(parent):].splitlines())) and len(cases)==sum(BATCHES)+16+15+6+12+16==137,'host SFT coverage')
    prefs=rows(ADD/'dpo_additions.jsonl')+prev.delta()[1]+p
    need(len(prefs)==len(set(x['id'] for x in prefs))==39 and prefs==rows(DATA/DPO)[-39:],'host preference coverage')
    need((REPORT/'production.log').read_text().splitlines()==[k+' production command dry run matches' for k in stages.DIRS],'dry commands')
    print('Local verification passed. CUDA smoke and trained evaluation outstanding. Serving disabled.')
if __name__=='__main__':verify()
