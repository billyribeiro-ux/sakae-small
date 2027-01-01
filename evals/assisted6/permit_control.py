"""Independent Rust control for the lifetime warning. Execute only inside the sealed Docker worker."""
import sys
from revise import ROOT,read,put,require,filehash
from runtime.v4_candidate.permit import inspect
import v4_smoke_relay as wire

OUTPUT=ROOT/'reports/continuation/permit-control.json'
CODE="""#![forbid(unsafe_code)]
use std::sync::Arc;
use tokio::sync::Semaphore;

pub async fn remaining_during_thumbnail(slots: Arc<Semaphore>) -> Option<usize> {
    let Ok(BINDING) = slots.clone().try_acquire_owned() else { return None; };
    tokio::task::yield_now().await;
    Some(slots.available_permits())
}

#[tokio::test]
async fn counts_reserved_capacity_across_yield_then_returns_it() {
    let slots = Arc::new(Semaphore::new(1));
    let observed = remaining_during_thumbnail(slots.clone()).await;
    assert_eq!(observed, Some(0));
    assert_eq!(slots.available_permits(), 1);
}
"""


def check(live=False):
    image=read(ROOT/'reports/v4_rust_coverage.json')['image']
    data=dict(worker=image,code=filehash(ROOT/'evals/assisted6/permit_control.py'),records={})
    for binding in ['_','_token']:
        src=CODE.replace('BINDING',binding)
        payload=wire.payload({'track':'rust_2024'},chr(96)*3+'rust\n'+src+chr(96)*3)
        alert=bool(inspect(src))
        g=wire.evaluate(image,payload) if live else read(OUTPUT)['records'][binding]['grade']
        wire.valid_reply(g)
        print(binding,alert,g['passed'],g['reason'],flush=True)
        require(wire.digest(payload)==g['id'] and g['passed'] is (binding!='_') and
                alert is (binding=='_') and g['reason']==('cargo_test_failed' if alert else 'cargo_test_ok'),'mismatch')
        data['records'][binding]=dict(grade=g,warning=alert)
    if live:put(OUTPUT,data)
    require(data==read(OUTPUT),'control changed')


if __name__=='__main__':check(sys.argv[1:]==['--grade'])
