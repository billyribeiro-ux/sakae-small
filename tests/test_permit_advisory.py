"""The permit advisory reads source only. It does not affect verification decisions."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime.v4_candidate.permit import inspect

BAD='let Ok(_) = state.slots.clone().try_acquire_owned() else { return; };'

class GuardCheck(unittest.TestCase):
    def test_discard(self):
        self.assertTrue(inspect(BAD))
        self.assertTrue(inspect(BAD.replace('Ok(_)','Ok( /* guard */ _ )').replace('_owned','')))
    def test_named(self):
        self.assertFalse(inspect(BAD.replace('Ok(_)','Ok(_guard)')))
    def test_unrelated(self):
        self.assertFalse(inspect('let Ok(_) = foo() else {return;};'+BAD.replace('Ok(_)','Ok(guard)')))
    def test_inert_text(self):
        for s in ['// '+BAD,'/* '+BAD+' */','let s = r#"'+BAD+'"#;','let s = "'+BAD+'";']:
            self.assertFalse(inspect(s))

if __name__=='__main__':unittest.main()
