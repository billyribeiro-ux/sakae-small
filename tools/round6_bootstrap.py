"""Repack only the bootstrap dependency fix. Require teardown and budget headroom."""
import io,lzma,sys,tarfile
from round6_transport import smoke,FIRST,BASE,PACK,read,put,filehash,require
from base6 import ROOT

NEW=FIRST.with_name('.v4-smoke6-bootstrap')
ARCHIVE=NEW/'smoke.tar.xz'
SCRIPT=ROOT/'tools/round6_remote.sh'


def pack():
    NEW.mkdir(mode=0o700,exist_ok=False)
    old=read(BASE/'bundle.json')
    require(filehash(PACK)==old['archive'],'payload mismatch')
    filters=[dict(id=lzma.FILTER_LZMA2,preset=3,dict_size=384*1024**2)]
    with tarfile.open(PACK,'r:xz') as src,lzma.open(ARCHIVE,'xb',filters=filters) as stream,tarfile.open(fileobj=stream,mode='w|') as out:
        for m in src:
            require(m.isfile(),'regular files only')
            if m.name=='sakae-mini/tools/round6_remote.sh':
                buf=SCRIPT.read_bytes()
                m.size=len(buf)
                out.addfile(m,io.BytesIO(buf))
            else:out.addfile(m,src.extractfile(m))
    with tarfile.open(PACK,'r:xz') as src,tarfile.open(ARCHIVE,'r:xz') as out:
        for a,b in zip(src,out,strict=True):
            require(a.name==b.name and b.isfile(),'membership drift')
            expected=SCRIPT.read_bytes() if a.name=='sakae-mini/tools/round6_remote.sh' else src.extractfile(a).read()
            require(expected==out.extractfile(b).read(),'unexpected change')
    put(NEW/'bundle.json',dict(old,archive=filehash(ARCHIVE),bootstrap=filehash(SCRIPT)))
    print(read(NEW/'bundle.json'))


def budget():
    # Count all four January 1 Round 6 pods, including both pre-recovery instances.
    prior=[read(ROOT/'reports/round6'/name) for name in ['initial-hardware.json','hardware.json']]
    prior.extend(read(path/'hardware.json') for path in (FIRST,BASE))
    require(len({p['start'] for p in prior})==4 and all(p['terminated'] and
            0<p['elapsed'] and 0<p['rate']<=3.30 for p in prior),'incomplete billing evidence')
    used=sum(max(p['estimated'],p['elapsed']*p['rate']/3600) for p in prior)
    smoke.LIMIT=1500
    bound=used+(smoke.LIMIT+330)*3.30/3600
    require(3.12<used<3.14 and bound<4.85 and smoke.BUDGET==5,'cumulative cap')
    print('Four prior attempts',used,'limit seconds',smoke.LIMIT,'estimate incl. reserve',bound,flush=True)


def run():
    a,b=[read(path/'hardware.json') for path in (FIRST,BASE)]
    require(all(r['terminated'] and r['rate']<=3.30 and not r.get('finished') for r in [a,b]),'unexpected past attempt')
    require("No module named 'PIL'" in (BASE/'host.log').read_text() and
            read(NEW/'bundle.json')['bootstrap']==filehash(SCRIPT),'wrong setup')
    smoke.BASE=NEW
    smoke.PACK=ARCHIVE
    budget()
    smoke.run()


if __name__=='__main__':
    if sys.argv[1:]==['--prepare']:pack()
    elif sys.argv[1:]==['--budget']:budget()
    elif sys.argv[1:]==['--smoke-only']:run()
    else:raise SystemExit('Choose --prepare or --smoke-only')
