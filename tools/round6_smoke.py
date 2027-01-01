"""Prepare and run a single disposable Round 6 rehearsal, with local isolated grading."""
import argparse
from contextlib import redirect_stdout
import datetime
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

from pack_round6_recovery import files, ROOT
sys.path.insert(0, str(ROOT/'evals/round6'))
from base6 import filehash, put, read, require, DATA, RECEIPT
from pod6 import KEY, IMAGE, GPU, RATE, rpc, ssh, stamp
import v4_smoke_relay as wire

BASE = ROOT/'exports/.v4-smoke6'
PACK = BASE/'smoke.tar.gz'
MANIFEST = ROOT/'data/sakae_mini_v4_round6.json'
WORKER = read(ROOT/'reports/v4_rust_coverage.json')['image']
LIMIT = 4200
BUDGET = 5.0


def prepare():
    BASE.mkdir(mode=0o700, exist_ok=True)
    require(not PACK.exists(), 'Bundle already exists')
    require(read(MANIFEST)['receipt']==filehash(DATA/RECEIPT),'manifest mismatch')
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        source = Path(tmp)/'sakae-mini'
        package = Path(tmp)/'release.tgz'
        with tarfile.open(package, 'w:gz', compresslevel=3) as tar:
            for name, path in files():
                if name.startswith(('exports/', 'tools/pack_', 'toolchains/v4/web/node_modules/')):
                    continue
                tar.add(path, arcname='sakae-mini/'+name, recursive=False)
            tar.add(ROOT/'tools/round6_remote.sh', arcname='sakae-mini/tools/round6_remote.sh')
        with tarfile.open(package) as tar:
            require(all(f.isfile() for f in tar),'file-only archive required')
            tar.extractall(tmp,filter='data')
        env=dict(os.environ,WORKSPACE=str(source),PYTHONDONTWRITEBYTECODE='1',SAKAE_COMPILER='docker-relay')
        subprocess.run(['bash','runpod_v4_round6_pipeline.sh','--verify-only'],cwd=source,env=env,check=True)
        subprocess.run(['bash','-n','tools/round6_remote.sh'],cwd=source,check=True)
        package.rename(PACK)
    put(BASE/'bundle.json',dict(archive=filehash(PACK),manifest=filehash(MANIFEST),worker=WORKER,
                               launcher=filehash(ROOT/'runpod_v4_round6_pipeline.sh')))
    print(read(BASE/'bundle.json'))


def inventory():
    return rpc('pod','list','--all')


def cleanup(uid,name):
    for _ in range(10):
        try:
            pods=[p for p in inventory() if p['name']==name]
            if not pods:
                return
            require(len(pods)==1 and (not uid or pods[0]['id']==uid),'pod identity changed')
            rpc('pod','delete',pods[0]['id'],deadline=20)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            pass
        time.sleep(4)
    raise RuntimeError('Unable to confirm pod cleanup: '+name)


def run():
    bundle=read(BASE/'bundle.json')
    require(bundle['archive']==filehash(PACK) and bundle['manifest']==filehash(MANIFEST)
            and bundle['worker']==WORKER,'bundle drift')
    require(KEY.is_file() and Path(str(KEY)+'.pub').is_file(),'SSH key missing')
    require(subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',WORKER],
                                  text=True).strip()==WORKER,'grader missing')
    require(not (BASE/'attempt.json').exists(),'This controller is single-use')
    before=rpc('user')
    require(not inventory() and before['clientBalance']>=BUDGET and before['currentSpendPerHr']==0,'account busy or low funds')
    quote=next(r for r in rpc('gpu','list') if r['gpuId']==GPU)
    require(quote['securePricePerHr']<=RATE and quote['secureCloud'] and quote['available'],'quote changed')
    require((LIMIT+300)*3.30/3600<BUDGET,'budget')
    name='sakae-r6-smoke-'+str(int(time.time()))
    record=dict(start=stamp(),name=name,mode='--smoke-only',bundle=bundle,rate=quote['securePricePerHr'],
                limit_seconds=LIMIT,gpu=GPU,image=IMAGE,training=False)
    put(BASE/'attempt.json',record)
    uid=None
    def timeout(*_):
        raise TimeoutError('disposable smoke deadline')
    start=time.monotonic()
    signal.signal(signal.SIGTERM,timeout)
    signal.signal(signal.SIGHUP,timeout)
    signal.signal(signal.SIGALRM,timeout)
    signal.alarm(LIMIT)
    try:
        pod=rpc('pod','create','--name',name,'--gpu-id',GPU,'--gpu-count','1','--cloud-type','SECURE',
                '--image',IMAGE,'--min-cuda-version','13.2','--container-disk-in-gb','88','--volume-in-gb','0',
                '--ports','22/tcp','--env',json.dumps({'PUBLIC_KEY':Path(str(KEY)+'.pub').read_text().strip()}),deadline=100)
        uid=pod.get('id') or pod.get('podId')
        require(uid,'missing id')
        put(BASE/'pod.json',dict(id=uid,name=name))
        print('Allocated',name,flush=True)
        while time.monotonic()-start<420:
            pod=rpc('pod','get',uid)
            record['rate']=float(pod.get('costPerHr') or record['rate'])
            require(pod['name']==name and record['rate']<=3.30 and not pod.get('volumeInGb'),'unexpected pod')
            conn=ssh(BASE,pod)
            if conn and subprocess.run(conn+['true'],capture_output=True,timeout=15).returncode==0:
                break
            time.sleep(6)
        else:
            raise TimeoutError('No SSH')
        print('Connected',round(time.monotonic()-start),flush=True)
        extract='tar -xJf smoke.tgz' if PACK.suffix=='.xz' else 'tar -xzf smoke.tgz'
        with PACK.open('rb') as stream:
            subprocess.run(conn+['cd /workspace && cat > smoke.tgz && echo "'+bundle['archive']+
                                 '  smoke.tgz" | sha256sum -c - && '+extract],
                           stdin=stream,check=True,timeout=840)
        remote='cd /workspace/sakae-mini && bash tools/round6_remote.sh 2>&1'
        with subprocess.Popen(conn+[remote],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                wire.relay(WORKER,child,training=False)
            finally:
                if child.poll() is None:
                    child.kill()
        record['finished']=True
    finally:
        signal.alarm(0)
        cleanup(uid,name)
        elapsed=time.monotonic()-start
        record.update(terminated=True,ended=stamp(),elapsed=elapsed,estimated=elapsed*record['rate']/3600)
        put(BASE/'hardware.json',record)
        print('Verified teardown',elapsed,record['estimated'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','run-smoke'])
    args=parser.parse_args()
    if args.action=='prepare':
        prepare()
    else:
        run()
