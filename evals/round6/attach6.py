"""Resume an allocated run when runpodctl returns connection fields under ssh."""
from pod6 import *
import io

def attach(base,owner):
    state=read(base/'pod.json')
    uid=state['id']
    pod=rpc('pod','get',uid)
    require(pod['name']==state['name'] and pod['name'].startswith('sakae-verify6-')
            and float(pod['costPerHr'])<=RATE and pod['volumeInGb']==0,'different pod')
    require(not (base/'device.json').exists() and not (base/'fresh').exists(),'previous attempt')
    path=base/'requests.tar.gz'
    verify(base)
    with tarfile.open(path) as archive:
        for name,p in [('requests.json',base/'requests.json'),('gpu6.py',HERE/'gpu6.py'),('remote6.sh',HERE/'remote6.sh'),
                       ('linux-cu.lock',ROOT/'toolchains/v4/linux-cu.lock'),('pipeline/v4_gpu_cache.py',ROOT/'pipeline/v4_gpu_cache.py'),
                       ('reports/v4_gpu_cache.json',ROOT/'reports/v4_gpu_cache.json')]:
            require(archive.extractfile(name).read()==p.read_bytes(),name)
        require(len(archive.getmembers())==6,'unexpected transfer')
    conn=ssh(base,dict(publicIp=pod['ssh']['ip'],portMappings={'22':pod['ssh']['port']}))
    require(conn,'missing ssh field')
    subprocess.run(conn+['true'],timeout=15,check=True)
    require('evals/round6/pod6.py' in subprocess.check_output(['ps','-p',str(owner),'-o','command='],text=True),'wrong owner')
    budget=int(state['name'].split('-')[-1])+LIMIT-int(time.time())-45
    require(60<budget<LIMIT,'time budget')
    def timeout(*args):raise TimeoutError('time limit')
    signal.signal(signal.SIGALRM,timeout)
    signal.signal(signal.SIGTERM,timeout)
    signal.alarm(budget)
    # The original launch process can only parse the REST endpoint format.
    # Suspend its boot loop while this controller holds the shorter deadline.
    os.kill(owner,signal.SIGSTOP)
    try:
        print('connected',budget,flush=True)
        with path.open('rb') as f:
            subprocess.run(conn+['mkdir -p /workspace/verify && cd /workspace/verify && cat > batch.tar.gz && '
                     'echo "'+filehash(path)+'  batch.tar.gz" | sha256sum -c - && tar xzf batch.tar.gz'],stdin=f,check=True,timeout=60)
        packets={p['settings']['panel']:p for p in read(base/'requests.json')}
        active=[]
        with subprocess.Popen(conn+['cd /workspace/verify && bash remote6.sh 2>&1'],stdout=subprocess.PIPE,text=True) as proc:
            try:
                for line in proc.stdout:
                    if line.startswith('V6 '):receive(base,packets,json.loads(line[3:]),active)
                    elif line.strip():print(line.strip()[:230],flush=True)
                require(proc.wait()==0 and not active and (base/'retry/done.json').exists(),'remote verification failed')
            finally:
                if proc.poll() is None:proc.kill()
    finally:
        signal.alarm(0)
        try:
            os.kill(owner,signal.SIGTERM)
            os.kill(owner,signal.SIGCONT)
            for _ in range(16):
                if (REPORT/'hardware.json').exists():break
                time.sleep(1)
        finally:
            release(uid)
            print('confirmed teardown',flush=True)


if __name__=='__main__':attach(Path(sys.argv[1]).resolve(),int(sys.argv[2]))
