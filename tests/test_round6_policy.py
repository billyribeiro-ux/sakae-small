"""Policy tests with in-memory fixtures. No checkpoint, compiler or GPU is launched."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import v4_candidate as candidate


class CandidatePolicy(unittest.TestCase):
    def setUp(self):
        self.keys=[t['id'] for t in candidate.panel('fresh')]
        self.outcomes=[dict(id=k,passed=True) for k in self.keys]

    def test_promotion_only_on_all_38(self):
        self.assertTrue(candidate.summarize(self.outcomes)['trained_panel_passed'])
        self.assertFalse(candidate.summarize(self.outcomes)['serving_authorized'])
        for i in range(38):
            trial=copy.deepcopy(self.outcomes)
            trial[i]['passed']=False
            self.assertFalse(candidate.summarize(trial)['trained_panel_passed'])

    def test_missing_duplicate_nonboolean_rejected(self):
        for malformed in [self.outcomes[:-1],self.outcomes+[self.outcomes[0]],self.outcomes[::-1],
                          [self.outcomes[1]]+self.outcomes[1:],[dict(self.outcomes[0],passed=1)]+self.outcomes[1:]]:
            with self.assertRaises(ValueError):candidate.summarize(malformed)

    def test_assisted_records_are_ineligible(self):
        for path in [candidate.REPORT,candidate.ROOT/'reports/assisted6',candidate.ROOT/'reports/examples6']:
            with self.assertRaises(ValueError):candidate.identity(path)

    def test_sealed_base_is_only_a_diagnostic(self):
        with patch.object(candidate.subprocess,'run') as proc:
            outcome=candidate.preflight(archive=False)
            self.assertEqual(outcome['base_passed'],12)
            self.assertEqual(outcome['trained_target'],38)
            self.assertEqual(proc.call_args.args[0][-1],'--verify-only')

    def test_disabled_if_live_smoke_fails(self):
        import subprocess
        with patch.object(candidate.sys,'platform','linux'),patch.object(candidate,'preflight'),\
             patch.object(candidate.subprocess,'run',side_effect=subprocess.CalledProcessError(1,'smoke')) as proc:
            with self.assertRaises(subprocess.CalledProcessError):candidate.train_sft()
            self.assertEqual(proc.call_count,1)
            self.assertEqual(proc.call_args.args[0][-1],'--smoke-only')

    def test_legacy_relay_never_trains(self):
        with patch.dict(candidate.os.environ,SAKAE_SMOKE_RELAY='1'),patch.object(candidate.subprocess,'run') as proc:
            with self.assertRaisesRegex(ValueError,'legacy relay'):candidate.train_sft()
            proc.assert_not_called()

    def test_protocol(self):
        packet=candidate.request_packet()
        self.assertTrue(packet['settings']['thinking'])
        self.assertFalse(any(packet['settings'][k] for k in ('system','examples','feedback')))
        events=[dict(event='start',packet=candidate.digest(packet))]
        events.extend(dict(event='answer',index=i,prompt=candidate.digest(ids),tokens=1,finish='stop',text='')
                      for i,ids in enumerate(packet['inputs']))
        events.append(dict(event='done',count=38))
        self.assertEqual(len(candidate.validate_events(events,packet)),38)
        for malformed in [events[:-1],events[:1]+events[2:],events[:2]+events[1:],
                          events[:1]+[dict(events[1],prompt='changed')]+events[2:]]:
            with self.assertRaises(ValueError):candidate.validate_events(malformed,packet)

    def test_sft_receipt(self):
        r=dict(schema='sakae-small-sft-receipt-v5',training_mode='lora',base_model='Qwen/Qwen3.5-9B',
               base_revision=candidate.REVISION,lora_r=64,lora_alpha=128,lora_modules=248,lora_tensors=496,
               visual_lora_tensors=0,mtp_lora_tensors=0,total_train_rows=5252,opt_steps=493,epochs=1.5,selection_rows=424,
               density_adjusted_rows=0,skipped_rows=0,max_seq_len=24576,peak_lr=2.5e-5,resume_adapter=None,
               init_val_loss=1.1,best_val_loss=.9,final_val_loss=1.,saved_best_step=420,
               batch_conflicts=candidate.read(candidate.REPORT/'runs.json')['runs'][0]['batch_conflicts'])
        candidate.verify_sft(r)
        for edit in [dict(opt_steps=2),dict(skipped_rows=1),dict(best_val_loss=1.1),
                     dict(best_val_loss=float('nan')),dict(lora_tensors=14),dict(batch_conflicts={})]:
            with self.assertRaises(ValueError):candidate.verify_sft(dict(r,**edit))

    def test_smoke_requires_behavior_and_a_real_update(self):
        probes=candidate.read(candidate.REPORT/'tokens.json')['host_probes']
        batch=dict(loss=.3,norm=.5)
        group=dict(kind='build',passed=[True]*7+[False],rewards=[1]*7+[0])
        retry=dict(kind='revision',passed=[True],original_indexes=[7])
        fix=dict(kind='bug_fix',passed=[True]*8)
        step=dict(loss=.001,norm=.008,kl=.001,kl_ema=.001)
        record=dict(revision=candidate.REVISION,receipt=candidate.filehash(candidate.DATA/candidate.RECEIPT),
                    bank=candidate.filehash(candidate.DATA/candidate.BANK),rank=64,alpha=128,
                    probes=probes,temporary_adapter_removed=True,preference=batch,
                    train=dict(batch,tokens=22356),vision=dict(batch,tokens=15255),
                    additional_sft=[dict(batch,rows=109)],additional_dpo={i:batch for i in range(16)},
                    additional_dpo_norm=1.,generation=group,update_source='build',attempts=[group,retry,fix],
                    acceptance=dict(build=dict(first_pass=7,recovered=1,after_retry=8,count=8),
                                    bug_fix=dict(first_pass=8,recovered=0,after_retry=8,count=8)),
                    behavior_passed=True,positive_update_group=True,reference_verified=True,passed=True,rl_updates=[step,step])
        candidate.check_smoke(record)
        for edit in [dict(passed=False),dict(temporary_adapter_removed=False),dict(additional_dpo={}),
                     dict(positive_update_group=False),dict(reference_verified=False),dict(rl_updates=[step]),
                     dict(rl_updates=[step,dict(step,kl_ema=.013)]),dict(attempts=[group,fix]),
                     dict(attempts=[group,dict(retry,original_indexes=[0]),fix]),
                     dict(update_source='revision',generation=retry)]:
            with self.assertRaises((ValueError,RuntimeError)):candidate.check_smoke(dict(record,**edit))


if __name__=='__main__':unittest.main()
