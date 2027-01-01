"""One compressed retry of a failed file transfer. Both attempts share one budget."""
import gzip
import hashlib
import lzma
import json
from pathlib import Path
import shutil
import round6_smoke as smoke
from base6 import filehash, put, read, require

FIRST=smoke.BASE
BASE=FIRST.with_name('.v4-smoke6-transport')
PACK=BASE/'smoke.tar.xz'


def verify():
    first=read(FIRST/'bundle.json')
    require(first['archive']==filehash(FIRST/'smoke.tar.gz'),'initial package changed')
    if not PACK.exists():
        BASE.mkdir(mode=0o700,exist_ok=True)
        filters=[dict(id=lzma.FILTER_LZMA2,preset=3,dict_size=384*1024**2)]
        with gzip.open(FIRST/'smoke.tar.gz') as f,lzma.open(PACK,'xb',filters=filters) as out:
            shutil.copyfileobj(f,out,1024*1024)
        put(BASE/'bundle.json',dict(first,archive=filehash(PACK)))
    require(read(BASE/'bundle.json')==dict(first,archive=filehash(PACK)),'transport mismatch')
    with gzip.open(FIRST/'smoke.tar.gz') as f,lzma.open(PACK) as g:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
        require(digest==hashlib.file_digest(g,'sha256').hexdigest(),'transport payload drift')
    print('Verified same uncompressed tar',digest,flush=True)


def retry():
    verify()
    previous=read(FIRST/'hardware.json')
    log=(FIRST/'host.log').read_text()
    require(previous['terminated'] and previous['bundle']==read(FIRST/'bundle.json') and
            previous['elapsed']<=560 and not previous.get('finished') and 'TimeoutExpired' in log
            and 'smoke.tgz: OK' not in log and 'V4_SMOKE_RESULT' not in log,'only retry a timed out transfer')
    smoke.BASE=BASE
    smoke.PACK=PACK
    smoke.LIMIT=3900
    require((previous['elapsed']+smoke.LIMIT+480)*3.30/3600<smoke.BUDGET,'cumulative cap')
    smoke.run()


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--retry-transfer']:retry()
    else:verify()
