"""Full validation on the reloaded selected adapter. Separate process avoids retained optimizer state."""
from dataset8 import *
from v4_policy import tag_validation,diversity_profile
import sft,sys,torch
from peft import PeftModel
from transformers import AutoProcessor,AutoModelForImageTextToText
def evaluate(folder):
    rows=tag_validation(diversity_profile(DATA),sft.load_jsonl(DATA/VALID))
    need(len(rows)==547 and sum(r['_v4_split']!='related' for r in rows)==424,'validation cohorts')
    proc=AutoProcessor.from_pretrained(sft.MODEL_ID,revision=sft.MODEL_REV,local_files_only=True,
        size={'shortest_edge':65536,'longest_edge':524288})
    tok=proc.tokenizer
    base=AutoModelForImageTextToText.from_pretrained(sft.MODEL_ID,revision=sft.MODEL_REV,local_files_only=True,
        dtype=torch.bfloat16,device_map={'':'cuda:0'})
    base.config.use_cache=False
    model=PeftModel.from_pretrained(base,str(folder),is_trainable=False,local_files_only=True).eval()
    need(model.active_adapter=='default' and not any(p.requires_grad for p in model.parameters()),'adapter reload')
    loss,domains=sft.evaluate_valid_detailed(model,rows,proc,tok.encode('<|im_start|>assistant\n',add_special_tokens=False),
         tok.convert_tokens_to_ids('<|im_end|>'),24576,DATA/'vlm_images')
    save(folder/'validation8.json',dict(rows=len(rows),selection=424,score=loss,domains=domains,
        corpus=stamp(DATA/RECEIPT),adapter=stamp(folder/'adapter_model.safetensors')))
if __name__=='__main__':evaluate(Path(sys.argv[1]))

