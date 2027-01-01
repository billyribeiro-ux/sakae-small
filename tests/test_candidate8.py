"""Offline guardrails. All synthetic receipts are test fixtures only."""
import sys,json,unittest
from pathlib import Path
from collections import Counter
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'evals/candidate8'))
import policy8 as p,skill8,rl8,stages,verify8,browser,lock8
from base6 import read

class Candidate8(unittest.TestCase):
    def test_schedule(self):
        verify8.verify()
        for key in stages.DIRS:
            cmd=stages.materialize(key)
            test=stages.materialize(key,'fake')
            self.assertEqual(cmd,test[:len(cmd)])
            self.assertEqual(test[len(cmd)],'--dry-run')
        for name in [p.BANK,p.VALID]:
            self.assertEqual((p.DATA/name).read_bytes(),(p.PARENT/name).read_bytes())
        self.assertEqual(stages.stages('--smoke-only'),())
        with self.assertRaises(KeyError):stages.stages('')

    def test_stale_release(self):
        with patch.object(lock8,'LOCK',p.REPORT/'tokens.json'),patch.object(lock8,'manifest',return_value={}):
            with self.assertRaises(ValueError):lock8.verify()

    def test_predecessor_and_partial_runs(self):
        events=read(ROOT/'reports/continuation/pod3.json')['evidence']
        prior,=[json.loads(x.removeprefix('V4_SMOKE_RESULT ')) for x in events if x.startswith('V4_SMOKE_RESULT ')]
        with self.assertRaisesRegex(ValueError,'smoke identity'):p.check_smoke(prior)
        self.assertRaises(ValueError,p.identity,p.REPORT/'pilot','sft')
        with patch.dict(stages.DIRS,sft=p.REPORT/'pilot'):
            with self.assertRaises(ValueError):stages.precheck('--train-sft')
            with self.assertRaises(ValueError):stages.precheck('--train-dpo')

    def test_rl_contract(self):
        tracks=sorted(set(x['track'] for x in p.rows(p.DATA/p.BANK)))
        hs=[dict(step=i,track=tracks[i%len(tracks)],grad_norm=.05,kl=.001,kl_ema=.001,
                mean_reward=.5,probe={'mean_nll':1.1}) for i in range(1,65)]
        doc=dict(history=hs,updates=dict(Counter(x['track'] for x in hs)),steps_completed=64,status='complete',final_kl_ema=.001)
        p.verify_rl(doc)
        for bad in [dict(steps_completed=62),dict(status='stopped'),dict(final_kl_ema=.04),dict(updates={})]:
            self.assertRaises(ValueError,p.verify_rl,{**doc,**bad})
        hs[42]['grad_norm']=float('nan')
        self.assertRaises(ValueError,p.verify_rl,doc)

    def test_repair_is_scoped(self):
        initial=rl8.rl.first_repair
        with self.assertRaises(ArithmeticError):
            with rl8.shared_repair():
                self.assertIsNot(rl8.rl.first_repair,initial)
                raise ArithmeticError
        self.assertIs(rl8.rl.first_repair,initial)

    def test_strict_scene(self):
        text=read(p.REPORT/'agent/current/delivery.answer.json')['text']
        spec=skill8.parse(text,'motion')
        for bad in ['{"start":0,'+text.strip()[1:],text+' {}','[]']:
            self.assertRaises(ValueError,skill8.parse,bad,'motion')
        for value in [True,float('inf'),float('nan'),10000,'()']:
            spec['start'][0]=value
            self.assertRaises(ValueError,skill8.parse,json.dumps(spec),'motion')
        for idx,value in [(0,'script'),(-1,'#fff000</script>')]:
            spec=skill8.parse(text,'motion')
            spec['moving'][0][idx]=value
            self.assertRaises(ValueError,skill8.parse,json.dumps(spec),'motion')
        self.assertIsNone(browser.decode(text,'html'))

    def test_geometry_direction(self):
        self.assertTrue(skill8.direction(dict(start=[100,100],end=[200,100]),'x+'))
        self.assertFalse(skill8.direction(dict(start=[100,100],end=[200,100]),'x-'))
        self.assertTrue(skill8.direction(dict(degrees=[0,0,90]),'rz+'))
        self.assertFalse(skill8.direction(dict(degrees=[90,0,0]),'rz+'))

    def test_dpo_coverage_and_regressions(self):
        primary=dict(ids=list(range(24)),mean_nll=.8)
        doc=dict(dpo_sha256=p.stamp(p.DATA/p.DPO),steps_completed=120,skipped_overlong=0,density_adjusted_pairs=0,
                 batch_conflicts=read(p.REPORT/'runs.json')['runs'][1]['batch_conflicts'],
                 intermediate_probes=[dict(primary,step=i) for i in range(8,121,8)],sft_probe=primary,dpo_probe=primary)
        p.verify_dpo(doc)
        for bad in [dict(steps_completed=119),dict(dpo_probe=dict(primary,mean_nll=.9)),dict(intermediate_probes=[])]:
            self.assertRaises(ValueError,p.verify_dpo,{**doc,**bad})

    def test_panel_independent_of_pretraining(self):
        trials=[dict(id=t['id'],passed=True) for t in p.panel('fresh')]
        s=p.summarize(trials)
        self.assertTrue(s['trained_panel_passed'])
        self.assertFalse(s['serving_authorized'])
        trials[0]['passed']=False
        self.assertFalse(p.summarize(trials)['trained_panel_passed'])
        self.assertRaises(ValueError,p.summarize,trials[::-1])
        self.assertRaises(ValueError,p.summarize,trials[:-1])
        trials[-1]['passed']=1
        self.assertRaises(ValueError,p.summarize,trials)

    def test_artwork_difference(self):
        a=browser.Image.new('RGB',(120,90),'#fff')
        b=a.copy()
        self.assertEqual(browser.pixels(a,b),0)
        b.paste((0,0,0),(0,0,60,90))
        self.assertEqual(browser.pixels(a,b),.5)


    def test_disconnected_and_retraced(self):
        from assembly8 import flags
        a=['line',0,0,10,0,2,'#884400']
        b=['line',10,0,0,0,2,'#880000']
        self.assertIn('retraces',flags(dict(start=[0,0],moving=[a,b]))[0])
        c=['circle',10,0,4,'#884400']
        self.assertEqual(flags(dict(start=[0,0],moving=[a,c])),[])
        d=['box',0,0,0,.5,4,.5,'#333333',[0,0,90]]
        sphere=['sphere',2,0,0,.1,'#444444']
        self.assertFalse(flags(dict(start=[0,0,0],moving=[d,sphere])))
        sphere[1]=2.2
        self.assertIn('disconnected',flags(dict(start=[0,0,0],moving=[d,sphere]))[0])
