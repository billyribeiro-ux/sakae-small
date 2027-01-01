"""Candidate 7 checks are offline. Fixtures never launch a GPU or trust model-supplied grades."""
from pathlib import Path
import sys,subprocess,unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'evals/candidate7'),str(ROOT/'evals')]
import integrate7 as data
import feedback7,host7,ownership7,estimate7,rehearse7
from v4_rust_fixture import bug_task
from base6 import read,rows,BANK

class TestCandidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task,=[r for r in rows(data.NEW/BANK) if r['id']==feedback7.UPLOAD]
        cls.bug=bug_task(cls.task)

    def test_validation_and_rl_unchanged(self):
        for relative in [BANK,data.VALID]:
            self.assertEqual((data.DATA/relative).read_bytes(),(data.NEW/relative).read_bytes())
        learn,prefer=data.delta()
        self.assertEqual(learn,rows(data.NEW/data.SFT)[-12:])
        self.assertEqual(prefer,rows(data.NEW/data.DPO)[-8:])
        self.assertFalse({x['id'] for x in learn}&{x['id'] for x in prefer})

    def test_proofs_and_optimization(self):
        rehearse7.verify_runs(read(data.OUT/'runs.json'))
        rehearse7.verify_tiny()
        for d in data.check()['browser'].values():
            self.assertTrue(d['tests']['good']['passed'])
            self.assertFalse(d['tests']['bad']['passed'])

    def test_callback_feedback_has_one_source_and_no_private_fields(self):
        text=read(data.OUT/'fresh/retries/plan.json')['inputs']['induced-E0271-0']['retry']['repair_input']
        self.assertEqual(text.count(chr(96)*3+'rust'),1)
        self.assertIn('Result',text)
        self.assertIn('E0271',text)
        self.assertIn('preserve the handler',text)
        grade=dict(read(data.OUT/'fresh/control/grade.json'),secret='hidden-check-payload')
        src=read(ROOT/'reports/rust-prefix/bug_fix-existing-1.answer.json')['text']
        self.assertNotIn('hidden-check-payload',str(feedback7.public_failure(self.bug,src,grade)))

    def test_warning_does_not_replace_source(self):
        p=data.OUT/'confirm/20270129'
        a=read(p/'bug_fix-existing-3.answer.json')
        g=read(p/'bug_fix-existing-3.grade.json')
        trial=feedback7.public_failure(self.bug,a['text'],g)
        self.assertIn('wildcard',trial['repair_input'])
        self.assertIn(a['text'].strip(),trial['repair_input'])
        self.assertEqual(trial['prompt'],self.bug['prompt'])

    def test_feedback_binding_and_cleanup(self):
        before=host7.host.revision_task
        with self.assertRaises(RuntimeError):
            with host7.use_feedback():
                self.assertIs(host7.host.revision_task,ownership7.revision_task)
                self.assertEqual(feedback7.policy7.retry7.parent,before)
                raise RuntimeError('exercise restoration')
        self.assertIs(before,host7.host.revision_task)

    def test_replay_has_one_retry_per_original_failure(self):
        first=read(data.OUT/'confirm/retries/plan.json')
        second=read(data.OUT/'paired/plan.json')
        self.assertEqual(first['seed'],second['seed'])
        self.assertEqual(len(second['inputs']),64)
        self.assertEqual(sum(bool(v['retry']) for v in second['inputs'].values()),7)
        for k,entry in first['inputs'].items():
            trial=second['inputs'][k]
            self.assertEqual((entry['original'],entry['grade'],bool(entry['retry'])),
                             (trial['original'],trial['grade'],bool(trial['retry'])))
        groups=read(data.OUT/'paired/scores.json')
        self.assertEqual(len(groups),8)
        self.assertTrue(all(r['after']==len(r['decisions'])==8 for r in groups.values()))

    def test_new_launcher_denies_persistent_training(self):
        proc=subprocess.run(['bash',str(ROOT/'runpod_candidate7_smoke.sh'),'--train'],capture_output=True)
        self.assertEqual(proc.returncode,2)

    def test_estimate_bound_to_work(self):
        self.assertEqual(estimate7.prices(),read(data.OUT/'estimate.json'))
        self.assertEqual(read(data.OUT/'sakae_mini_v4_candidate7.tokens.json')['train']['exposures'],7896)

    def test_ownership_contrast_changes_only_build_prompts(self):
        old=read(data.OUT/'prospective/retries/plan.json')
        new=read(data.OUT/'ownership-stress/plan.json')
        self.assertEqual(old['initial'],new['initial'])
        self.assertEqual(old['seed'],new['seed'])
        changed={k for k,row in new['inputs'].items() if old['inputs'][k]!=row}
        self.assertEqual(changed,{f'stress-build-{i}' for i in range(8)})
        for key in changed:
            x,y=old['inputs'][key],new['inputs'][key]
            self.assertEqual((x['grade'],x['original']),(y['grade'],y['original']))
            self.assertIn('inside the argument list',y['retry']['repair_input'])

    def test_final_groups_and_stress(self):
        paired=read(data.OUT/'ownership-paired/scores.json')
        stress=read(data.OUT/'ownership-stress/scores.json')
        self.assertEqual(len(paired),8)
        self.assertEqual(len(stress),4)
        self.assertTrue(all(x['after']==8 for x in (*paired.values(),*stress.values())))
        self.assertEqual(stress['bug_fix-existing']['first'],8)
        self.assertEqual(stress['build-existing']['first'],8)
