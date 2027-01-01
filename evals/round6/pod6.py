"""One temporary, SSH-only H100. Bound the launch time, verify termination, keep grading local."""
from base6 import *
import os, subprocess, time, re, tarfile, signal, threading
from datetime import datetime,timezone
from decode6 import settings
from seal6 import verify
GPU='NVIDIA H100 NVL'
IMAGE='runpod/pytorch:3.1.1-cu1320-torch2150-ubuntu2404'
LIMIT=2920
RATE=3.19
KEY=Path.home()/'.runpod/ssh/runpodctl-ssh-key'


def rpc(*args,deadline=40):
    proc=subprocess.run(['runpodctl',*args],capture_output=True,text=True,timeout=deadline)
    if proc.returncode:
        raise ValueError('runpodctl '+str(args[:2])+' '+proc.stderr[:175])
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def stamp():
    return datetime.now(timezone.utc).isoformat()


def listed():
    items=rpc('pod','list')
    require(isinstance(items,list),'unexpected list')
    return items


def release(uid):
    for _ in range(10):
        try:
            if uid not in [p['id'] for p in listed()]:return
            subprocess.run(['runpodctl','pod','delete',uid],capture_output=True,timeout=18,check=False)
            time.sleep(3)
            if uid not in [p['id'] for p in listed()]:return
        except (OSError,ValueError,subprocess.TimeoutExpired):
            pass
        time.sleep(3)
    raise RuntimeError('check RunPod termination now')


def package(base):
    verify(base)
    items={'requests.json':base/'requests.json','gpu6.py':HERE/'gpu6.py','remote6.sh':HERE/'remote6.sh',
           'pipeline/v4_gpu_cache.py':ROOT/'pipeline/v4_gpu_cache.py','linux-cu.lock':ROOT/'toolchains/v4/linux-cu.lock',
           'reports/v4_gpu_cache.json':ROOT/'reports/v4_gpu_cache.json'}
    for panel_request in read(items['requests.json']):
        name=panel_request['settings']['panel']
        require(panel_request['settings']==settings(name) and
                digest(panel_request)==read(REPORT/'prompts.json')[name]['packet'],'request drift')
    path=base/'requests.tar.gz'
    with tarfile.open(path,'w:gz') as tf:
        for filename,src in items.items():
            require(src.is_file() and not src.is_symlink(),filename)
            tf.add(src,arcname=filename,recursive=False)
    return path,{k:filehash(v) for k,v in items.items()}


def receive(base,packets,event,active):
    kind=event['event']
    if kind=='ready':
        require(event['script']==filehash(HERE/'gpu6.py') and event['snapshot']==settings('fresh')['revision']
                and 'H100' in event['name'] and event['transformers']=='5.27.1'
                and event['torch'].split('+')[0]=='2.16.0','wrong hardware or software')
        put(base/'device.json',event)
        print('verified hardware and runtime',event['name'],flush=True)
        return
    if kind=='start':
        name=event['panel']
        p=packets[name]
        require(not active and event['packet']==digest(p),'invalid batch')
        out=base/name
        out.mkdir()
        put(out/'run.json',dict(config=p['settings'],device=read(base/'device.json')['name'],packet=event['packet'],
                                stops=event['stops']))
        active.append(name)
        print('started',name,flush=True)
        return
    name,=active
    out=base/name
    if kind=='answer':
        idx=event['index']
        ids=packets[name]['inputs'][idx]
        task=panel(name)[idx]
        require(event['prompt']==digest(ids),'input drift')
        k=task['id']
        record=dict(id=k,task=digest(task),prompt=event['prompt'],input_tokens=len(ids),tokens=event['tokens'],
                    sequence=event['sequence'],response=sha(event['text'].encode()),text=event['text'],finish=event['finish'])
        tmp=out/(k+'.part')
        require(not (out/(k+'.answer.json')).exists(),'duplicate answer')
        put(tmp,record)
        tmp.rename(out/(k+'.answer.json'))
        print(name,k,event['tokens'],event['finish'],flush=True)
    elif kind=='progress':print(name,event['steps'],event['done'],flush=True)
    elif kind=='done':
        require(len(list(out.glob('*.answer.json')))==event['count']==len(panel(name)),'missing results')
        put(out/'done.json',event)
        active.clear()
        print('complete',name,event['count'],event['elapsed'],flush=True)
    else:raise ValueError('unknown event')


def ssh(base,pod):
    ip=pod.get('publicIp')
    port=(pod.get('portMappings') or {}).get('22')
    if not port:
        for entry in (pod.get('runtime') or {}).get('ports') or []:
            if int(entry.get('privatePort',0))==22:
                ip=entry['ip']
                port=entry['publicPort']
    if not ip or not port:
        connection=pod.get('ssh') or {}
        ip=connection.get('ip')
        port=connection.get('port')
    if not ip or not port:return None
    require(re.fullmatch(r'[0-9.]+',ip) and 1<=int(port)<=65535,'bad endpoint')
    return ['ssh','-F','/dev/null','-p',str(port),'-o','ConnectTimeout=7','-o','BatchMode=yes',
            '-o','IdentitiesOnly=yes','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=5',
            '-o','StrictHostKeyChecking=accept-new','-o','UserKnownHostsFile='+str(base/'known_hosts'),
            '-i',str(KEY),'root@'+ip]


def launch(base):
    path,files=package(base)
    require(not any((base/k).exists() for k in ['fresh','retry','pod.json','device.json']),'prior attempt')
    require(KEY.exists() and (KEY.parent/(KEY.name+'.pub')).exists(),'ssh key unavailable')
    name='sakae-verify6-'+str(int(time.time()))
    quote=next(r for r in rpc('gpu','list') if r['gpuId']==GPU)
    require(quote['securePricePerHr']<=RATE and quote['available'] and quote['secureCloud'],'quote unavailable')
    before=rpc('user')
    require(before['clientBalance']>=3 and before['currentSpendPerHr']==0 and not listed(),'account changed')
    begin=time.monotonic()
    start=stamp()
    uid=None
    def timeout(*args):raise TimeoutError('pod time limit')
    signal.signal(signal.SIGALRM,timeout)
    signal.signal(signal.SIGTERM,timeout)
    signal.alarm(LIMIT)
    cost=quote['securePricePerHr']
    try:
        created=rpc('pod','create','--cloud-type','SECURE','--gpu-id',GPU,'--gpu-count','1','--image',IMAGE,
           '--container-disk-in-gb','74','--volume-in-gb','0','--ports','22/tcp','--name',name,
           '--env',json.dumps({'PUBLIC_KEY':Path(str(KEY)+'.pub').read_text().strip()}),deadline=120)
        uid=created.get('id') or created.get('podId')
        if not uid:uid=next(p['id'] for p in listed() if p.get('name')==name)
        put(base/'pod.json',dict(id=uid,name=name))
        print('allocated',name,flush=True)
        deadline=begin+660
        while time.monotonic()<deadline:
            pod=rpc('pod','get',uid)
            cost=float(pod.get('costPerHr') or cost)
            require(cost<=3.25 and pod['name']==name and not pod.get('volumeInGb',0),'wrong pod')
            conn=ssh(base,pod)
            if conn and subprocess.run(conn+['true'],capture_output=True,timeout=15).returncode==0:break
            time.sleep(7)
        else:raise TimeoutError('no SSH')
        print('SSH ready',round(time.monotonic()-begin),flush=True)
        with path.open('rb') as f:
            subprocess.run(conn+['mkdir -p /workspace/verify && cd /workspace/verify && cat > batch.tar.gz && '
                     'echo "'+filehash(path)+'  batch.tar.gz" | sha256sum -c - && tar xzf batch.tar.gz'],stdin=f,check=True,timeout=60)
        packets={p['settings']['panel']:p for p in read(base/'requests.json')}
        active=[]
        with subprocess.Popen(conn+['cd /workspace/verify && bash remote6.sh 2>&1'],stdout=subprocess.PIPE,text=True) as proc:
            try:
                for line in proc.stdout:
                    if line.startswith('V6 '):receive(base,packets,json.loads(line[3:]),active)
                    elif line.strip():print(line.strip()[:240],flush=True)
                result=proc.wait()
                if result!=0 and not (base/'fresh').exists():
                    print('setup failed, keeping this instance available briefly for diagnosis',flush=True)
                    for _ in range(75):
                        if (base/'finish-setup').exists():break
                        time.sleep(4)
                require(result==0 and not active and (base/'retry/done.json').exists(),'remote verification failed')
            finally:
                if proc.poll() is None:proc.kill()
    finally:
        signal.alarm(0)
        if not uid:
            uid=next((p['id'] for p in listed() if p.get('name')==name),None)
        if uid:
            release(uid)
            elapsed=time.monotonic()-begin
            record=dict(secure=True,gpu=GPU,start=start,ended=stamp(),elapsed=elapsed,terminated=True,
                        image=IMAGE,quote=quote['securePricePerHr'],rate=cost,estimated=elapsed*cost/3600,
                        transferred=files,limit_seconds=LIMIT,training=False)
            put(REPORT/'hardware.json',record)
            print('confirmed deleted',elapsed,record['estimated'],flush=True)


if __name__=='__main__':launch(Path(sys.argv[1]).resolve())
