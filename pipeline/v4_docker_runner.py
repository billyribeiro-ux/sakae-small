"""Run the sealed GPU launcher with per-answer Docker grading over authenticated SSH."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import v4_rust_fixture as f
import v4_smoke_relay as wire

ROOT = Path(__file__).resolve().parents[1]


def regression_controls(image):
    task = json.loads(wire.contracts())[f.UPLOAD]
    fix = f.bug_task(task)
    regression="""
    #[tokio::test]
    async fn must_hold() {
        static S: std::sync::OnceLock<Arc<Semaphore>>=std::sync::OnceLock::new();
        let slots=Arc::new(Semaphore::new(1));
        S.set(slots.clone()).unwrap();
        let app=router(Arc::new(DashMap::new()),slots,|_,_|Box::pin(async{
            assert_eq!(S.get().unwrap().available_permits(),0);
            Ok(())
        }));
        let req=Request::post("/v4rl/v4r_01/proof").body(Body::from("packet")).unwrap();
        assert_eq!(app.oneshot(req).await.unwrap().status(),204);
    }
}
"""
    effective=f.SOURCE.rstrip()[:-1]+regression
    bogus=effective.replace('assert_eq!(S.get().unwrap().available_permits(),0);','assert_eq!(1,1);')

    for code,reason in [(effective,'cargo_test_ok'), (bogus,'ineffective_repair_regression'),
                        (f.SOURCE,'missing_repair_regression'),
                        (f.mutants()['early_release'],'upload_contract_failed')]:
        result=wire.evaluate(image,wire.payload(fix,f.fence(code)))
        if result['reason']!=reason:
            raise RuntimeError('Regression control failed '+str(result))
        print('Regression control',reason,flush=True)


def command(host, mode):
    if mode not in ('--smoke-only','--train') or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', host):
        raise ValueError('Supply an SSH config alias and a valid launcher mode')
    return ['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ForwardAgent=no',
            '-o','ClearAllForwardings=yes','-o','ServerAliveInterval=20','-o','ServerAliveCountMax=6',
            host,'cd /workspace/sakae-mini && WORKSPACE="$PWD" SAKAE_COMPILER=docker-relay '
            'bash runpod_v4_apex_pipeline.sh '+mode]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for flag in ('--self-test','--smoke-only','--train'):
        modes.add_argument(flag,action='store_const',const=flag,dest='mode')
    parser.add_argument('--host',help='SSH config alias for the prepared GPU host')
    args=parser.parse_args()
    argv=None if args.mode=='--self-test' else command(args.host or '',args.mode)
    subprocess.run([sys.executable,'pipeline/v4_preflight.py'],cwd=ROOT,check=True)
    image=wire.build()
    print('Worker image',image,flush=True)
    regression_controls(image)
    if argv is None:
        wire.controls(lambda t,s:wire.evaluate(image,wire.payload(t,s)))
        return
    with subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
        try:
            wire.relay(image,child,training=args.mode=='--train')
        finally:
            if child.poll() is None:
                child.terminate()


if __name__=='__main__':
    main()
