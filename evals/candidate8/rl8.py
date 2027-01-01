"""One shared repair context per group, using the tested ownership guidance on the upload exercise."""
from contextlib import contextmanager
import dataset8
import ownership7
import rlvr_grpo_v3 as rl

@contextmanager
def shared_repair():
    previous=rl.first_repair
    def select(task,tok,answers,results):
        index,retry=previous(task,tok,answers,results)
        if retry is None or task['id']!=rl.rust.UPLOAD:return index,retry
        ids=answers[index]
        code=tok.decode(ids[:-1] if ids[-1]==tok.eos_token_id else ids,skip_special_tokens=False)
        return index,ownership7.revision_task(task,code,results[index])
    try:
        rl.first_repair=select
        yield
    finally:
        rl.first_repair=previous

if __name__=='__main__':
    with shared_repair():raise SystemExit(rl.main())

