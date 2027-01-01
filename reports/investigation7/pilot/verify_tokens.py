"""Reconstruct the exact input and response for each saved output from local token IDs."""
from reference import *
from transformers import AutoTokenizer
tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True)
source=read(HERE/'plan.json')['training_ids']
records=[]
for sub,panel,conditions in [('', 'briefs.json',['before','after','examples','combined']),('transfer','transfer.json',['examples','combined'])]:
    for task in read(HERE/panel):
        for mode in conditions:
            r=read(HERE/sub/mode/(task[0]+'.answer.json'))
            chat=messages(task) if mode in ('examples','combined') else [dict(role='user',content=task[-1])]
            rendered=tok.apply_chat_template(chat,tokenize=False,add_generation_prompt=True,enable_thinking=False)
            q=tok.encode(rendered,add_special_tokens=False)
            require(digest(q)==r['request'] and tok.decode(r['seq'])==r['text'] and sha(r['text'].encode())==r['hash'],'mismatched '+mode+' '+task[0])
            require(len(r['seq'])==r['tokens'] and (r['finish']=='length')==(r['tokens']==CAP) and r['finish'] in ['stop','length'],'limit drift')
            records.append(dict(id=r['id'],panel=panel,mode=mode,prompt=r['request'],output=r['hash'],tokens=r['tokens']))
require(len(records)==48 and len({r['prompt'] for r in records})==24,'incomplete')
if sys.argv[1:]==['--record']:put(HERE/'verified_tokens.json',records)
require(records==read(HERE/'verified_tokens.json'),'records drift')
print('Reconstructed 24 paired inputs and all 48 answers,',sum(r['tokens'] for r in records),'output tokens.')

