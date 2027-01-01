"""Compare reconstructed program structure without consulting variant labels."""
import json, subprocess
import v4_ready as ready
import v4_patterns as patterns
import v4_arch as arch

DEST=arch.ROOT/'reports/v4_syntax_profiles.json'

def measure():
    original,current={},{}
    base=ready.parent_corpus()[1]
    parent=patterns.assemble(base,arch.load(patterns.CERT)['recipes'],original)
    material=arch.rebuild(parent,current)
    for file,data in ready.extend(material).items():
        arch.require(data==(ready.OUT/file).read_bytes(),'unexpected active '+file)
    programs={}
    for label,ts,scenes in [('prior',original['ts'],original['scenes']),('active',current['kernels'],current['slides'])]:
        for kind in ('layout','spatial','service'):
            programs[kind+'_'+label]=[c['good'] for c,_ in ts if c['kind']==kind]
        programs['scenes_'+label]=[src for src,_,_ in scenes]
    programs['panels']=[src for src,_,_ in current['panels']]
    node=subprocess.run(['node',arch.WEB/'syntax-profiles.cjs'],input=json.dumps(programs),text=True,capture_output=True)
    if node.returncode:raise ValueError(node.stderr[-1100:])
    return dict(parent=arch.hashes(parent),material=arch.hashes(material),profiles=json.loads(node.stdout))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',action='store_true')
    result=measure()
    if parser.parse_args().record:ready.write(DEST,result)
    else:arch.require(result==arch.load(DEST),'program structure changed')
    for key,values in result['profiles'].items():
        print(key,{k:[v['tasks'],v['profiles'],v['sizes'][0],v['sharedPairs']] for k,v in values.items()})

