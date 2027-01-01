"""Confirm the complete training corpus rebuilds byte-for-byte without replacing it."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import build_v4_apex_corpus as corpus
import build_rlvr_v3_prompts as rl
from v4_quality import ROOT,verify_inputs,fingerprint

def main():
    data=corpus.OUT_DIR
    bank=rl.OUT_PATH
    verify_inputs(data,bank)
    with TemporaryDirectory(dir=data.parent,prefix='.v4-build-') as tmp:
        path=Path(tmp)
        stage=path/data.name
        (stage/'quarantine').mkdir(parents=True)
        try:
            rl.OUT_PATH=path/bank.name
            if rl.main()!=0 or fingerprint(rl.OUT_PATH)!=fingerprint(bank):
                raise ValueError('RLVR prompt regeneration drift')
        finally:
            rl.OUT_PATH=bank
        if corpus.build(stage)!=0:
            raise RuntimeError('Candidate build failed')
        verify_inputs(stage,bank)
        def files(root):
            return {str(p.relative_to(root)):fingerprint(p) for p in root.rglob('*') if p.is_file()}
        rebuilt=files(stage)
        current=files(data)
        if current!=rebuilt:
            raise ValueError([k for k in set(current)|set(rebuilt) if current.get(k)!=rebuilt.get(k)])
        result=dict(passed=True,receipt=current['V4_APEX_CORPUS_RECEIPT.json'],
                    files=len(current),bank=fingerprint(bank))
        (ROOT/'reports/v4_rebuild.json').write_text(json.dumps(result,indent=2)+'\n')
        print(result)
if __name__=='__main__':main()
