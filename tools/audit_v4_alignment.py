"""Recheck prompt boundaries and the entire active V4 scheduling cycle offline."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'pipeline')]
from dpo_train_v4 import encode_pair
import rlvr_grpo_v3 as trainer
from v4_quality import fingerprint


def verify(model):
    from transformers import AutoTokenizer
    data = ROOT / 'data/sakae_mini_v4_ready'
    pin = json.loads((ROOT / 'reports/v4_gpu_cache.json').read_bytes())[0]
    for key in ('tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja'):
        if fingerprint(model / key) != pin['files'][key][1]:
            raise ValueError('Wrong tokenizer file ' + key)
    tok = AutoTokenizer.from_pretrained(str(model), local_files_only=True)
    bank = data / 'rlvr_v4_prompts.jsonl'
    tasks = trainer.training_tasks(SimpleNamespace(prompts_jsonl=bank, data_dir=data))
    if not trainer.balanced(tasks) or trainer.verify_all_benches_disjoint(tasks):
        raise ValueError('RL bank imbalance or leakage')
    ids = {row['id'] for row in tasks}
    counts = Counter(t['track'] for t in tasks)
    if len(ids) != 192 or len(counts) != 6 or set(counts.values()) != {32}:
        raise ValueError('Expected six tracks of 32 unique tasks')
    cycles = {}
    for seed in (20261229, 20261231, int(fingerprint(data / 'sft_train.jsonl')[:8], 16)):
        order = trainer.v2.stratified_mixed_domain_schedule(tasks, seed=seed)
        if len(order) != 192 or {row['id'] for row in order} != ids:
            raise ValueError('Omitted or repeated prompt')
        for i in range(0, len(order), 6):
            if {row['track'] for row in order[i:i + 6]} != set(counts):
                raise ValueError(f'Unbalanced block {i} at seed {seed}')
        cycles[str(seed)] = len(order) // 6
    lengths = [len(trainer.rollout_prompt(tok, task, 2048)) for task in tasks]
    if not 0 < min(lengths) <= max(lengths) <= 2048:
        raise ValueError('RL prompt outside local smoke budget')
    pairs = data / 'dpo_v4_train.jsonl'
    seen = set()
    for row in map(json.loads, pairs.read_bytes().splitlines()):
        prompt, chosen, rejected = encode_pair(tok, row, 20480)
        if row['id'] in seen or not prompt or chosen == rejected:
            raise ValueError('Bad preference ' + row['id'])
        seen.add(row['id'])
    if len(seen) != 1881:
        raise ValueError('Incomplete preference audit')
    return dict(rl_bank=fingerprint(bank), dpo=fingerprint(pairs), prompted=len(ids), tracks=counts,
                complete_blocks=cycles, max_prompt=max(lengths), verified_prefixes=2 * len(seen),
                pairs=len(seen), tokenizer=fingerprint(model / 'tokenizer.json'))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('model', type=Path)
    print(json.dumps(verify(cli.parse_args().model), indent=2, sort_keys=True))
