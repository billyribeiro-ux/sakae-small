"""Verified edits and shipping reviews. Independent analytic references for sampled 3D trajectories."""
import json, math, sys, tempfile, itertools
from pathlib import Path
from v4_quality import ROOT, apply_patch
from v4_diversity import PASS, AUD, supervised, user, fence
from v4_workshop_gate import WEB, run
from build_v4_apex_corpus import IDE_TOOLS
from grade_ship_auditor import validate_auditor_response

# p is normalized scroll time. Coordinates in a common right-handed object space.
RAILS = [
 ('Turntable','yaw through one turn while lifting by p','Math.cos(2*Math.PI*p),p,Math.sin(2*Math.PI*p)',lambda u:(math.cos(math.tau*u),u,math.sin(math.tau*u))),
 ('Lissajous','two horizontal and three vertical waves, receding','Math.sin(4*Math.PI*p),Math.sin(6*Math.PI*p),1-p',lambda u:(math.sin(2*math.tau*u),math.sin(3*math.tau*u),1-u)),
 ('Lift','rise quadratically between two sliding rails','1-2*p,p*p,p',lambda u:(1-2*u,u*u,u)),
 ('Orbit','elliptical orbit in the xy plane at depth 2','2*Math.cos(2*Math.PI*p),Math.sin(2*Math.PI*p),2',lambda u:(2*math.cos(math.tau*u),math.sin(math.tau*u),2)),
 ('Arch','parabolic overhead crossing with depth ramp','2*p-1,4*p*(1-p),p/2',lambda u:(2*u-1,1-(2*u-1)**2,u/2)),
 ('Inertia','decaying lateral oscillation','Math.exp(-3*p)*Math.cos(7*p),1-p,-p',lambda u:(math.cos(7*u)/math.exp(3*u),1-u,-u)),
 ('Rack','approach on a logarithmic dolly','p,-1,2**(1-p)',lambda u:(u,-1,2**(1-u))),
 ('Page','quarter turn of a page at mid-height','Math.cos(p*Math.PI/2),.5,Math.sin(p*Math.PI/2)',lambda u:(math.cos(u*math.pi/2),.5,math.sin(u*math.pi/2))),
 ('Rail','accelerate and brake on a diagonal','p*p*(3-2*p),p-1,1-2*p',lambda u:(3*u*u-2*u**3,u-1,1-2*u)),
 ('Fold','symmetric tent with a crease halfway','p,1-Math.abs(2*p-1),p*p',lambda u:(u,2*min(u,1-u),u*u)),
 ('Spiral','growing spiral with an axial drop','p*Math.cos(4*Math.PI*p),p*Math.sin(4*Math.PI*p),-p',lambda u:(u*math.cos(2*math.tau*u),u*math.sin(2*math.tau*u),-u)),
 ('Bounce','two bounces across the viewport','-p,Math.abs(Math.sin(2*Math.PI*p)),1+p',lambda u:(-u,abs(math.sin(math.tau*u)),1+u)),
 ('Bezier','quadratic camera arc through a control hull','p*p,2*p*(1-p),(1-p)**2',lambda u:(u*u,2*(u-u*u),1+u*u-2*u)),
 ('Cascade','stagger three linear reveals','Math.min(1,3*p),Math.max(0,Math.min(1,3*p-1)),Math.max(0,3*p-2)',lambda u:tuple(max(0,min(1,u*3-i)) for i in range(3))),
 ('Twist','accelerating rotation about the x axis','1-p,Math.cos(p*p*5),Math.sin(p*p*5)',lambda u:(1-u,math.cos(5*u*u),math.sin(5*u*u))),
 ('Tilt','side view of a reclining panel','-1,Math.cos(p),-Math.sin(p)',lambda u:(-1,math.cos(u),-math.sin(u)))]
# Each defect is type-correct. Comparing to fixed probes distinguishes the alternatives.
MEASURES=[
 ('screenX','horizontal perspective, focal length 400 and positive depth 5+z','400*x/(5+z)','400*x/(5-z)',lambda x,y,z:x/(5+z)*400),
 ('screenY','canvas y at center 250, focal length 180, depth 4+z and y up','250-180*y/(4+z)','250+180*y/(4+z)',lambda x,y,z:250-y/(4+z)*180),
 ('sdf','signed distance to a unit sphere centered at (0,1,0)','Math.hypot(x,y-1,z)-1','Math.hypot(x,y+1,z)-1',lambda x,y,z:math.dist((x,y,z),(0,1,0))-1),
 ('iso','vertical isometric offset at 32 px per cell and 48 px per elevation unit','16*(x+z)-48*y','16*(x-z)-48*y',lambda x,y,z:16*x+16*z-48*y),
 ('falloff','unit light at (0,0,-2) with inverse squared distance softened by adding 1 to the denominator','1/(1+x*x+y*y+(z+2)**2)','1/(1+Math.hypot(x,y,z+2))',lambda x,y,z:1/(1+math.dist((x,y,z),(0,0,-2))**2)),
 ('clip','signed plane distance for normal (2,-1,2) and offset 1 in the plane equation','(2*x-y+2*z+1)/3','2*x-y+2*z+1',lambda x,y,z:(math.sumprod([x,y,z],[2,-1,2])+1)/3),
 ('focus','absolute depth difference from the focal plane z=0.75','Math.abs(z-.75)','Math.abs(z+.75)',lambda x,y,z:abs(.75-z)),
 ('dolly','angular diameter in radians for a sprite spanning two units at depth 6+z','2*Math.atan2(1,6+z)','Math.atan2(1,6+z)',lambda x,y,z:2*math.atan(1/(6+z))),
 ('shadow','x projected onto ground along direction (2,-3,1)','x+2*y/3','x-2*y/3',lambda x,y,z:x+y/3*2),
 ('distance','distance to the guide through (1,-1) parallel to z','Math.hypot(x-1,y+1)','Math.hypot(x-1,y+1,z)',lambda x,y,z:math.dist((x,y),(1,-1))),
 ('parallax','disparity for baseline .3 and focal length 200 at depth 3+z','60/(3+z)','60*(3+z)',lambda x,y,z:.3/(3+z)*200),
 ('yaw','new x after rotating the object by 30 degrees about positive y','x*Math.cos(Math.PI/6)+z*.5','x*Math.cos(30)+z*.5',lambda x,y,z:(math.sqrt(3)*x+z)/2),
 ('roll','new y after a positive 45 degree roll in the xy plane','(x+y)*Math.SQRT1_2','(x-y)*Math.SQRT1_2',lambda x,y,z:(x+y)/math.sqrt(2)),
 ('fog','transmittance with density .25 through distance 4+z','Math.exp(-.25*(4+z))','1-Math.exp(-.25*(4+z))',lambda x,y,z:1/math.exp(1+z/4)),
 ('zoom','distance to an eye at (3,2,1)','Math.hypot(3-x,2-y,1-z)','Math.hypot(3-x,2-y,1+z)',lambda x,y,z:math.dist((3,2,1),(x,y,z))),
 ('depth','orthographic NDC depth for 4+z on [1,8] mapped to [-1,1]','2*(3+z)/7-1','(3+z)/7',lambda x,y,z:(2*z-1)/7)]
PROBES=[0,.11,.23,.416,.5,.68,.79,.937,1,.35]
def cases():
    seen=set()
    # Cross timings and projections, excluding axes invisible to this trajectory.
    for offset in range(len(MEASURES)):
        for i,(scene,brief,path,rail) in enumerate(RAILS):
            name,metric,expression,fault,oracle=MEASURES[(i*3+offset)%len(MEASURES)]
            coords=[rail(u) for u in PROBES]
            vector=tuple(round(oracle(*xyz),10) for xyz in coords)
            if len(set(vector))<4 or vector in seen:continue
            seen.add(vector)
            signature=f'export function {name}(p: number): number {{'
            start=f'  const [x,y,z] = [{path}];\n'
            body=start+f'  return {expression};'
            bug=start+f'  return {fault};'
            src=signature+'\n'+body+'\n}'
            broken=src.replace(body,bug)
            fp=f'src/lib/{scene}.ts'
            contract=f'For the {scene} scroll scene ({brief}), keep [x,y,z] = [{path}] at p in [0,1]. Compute {metric} via {name}.'
            probes=list(zip(PROBES,vector))
            check=f'for (const [p,expected] of {json.dumps(probes)}) {{\n  const actual = {name}(p);\n  if (!Number.isFinite(actual) || Math.abs(actual-expected)>1e-7) throw Error("wrong {name} at "+p);\n}}'
            yield contract,fp,src,broken,body,bug,check,probes

def call(idx,name,**kw):
    return dict(role='assistant',content='',tool_calls=[dict(type='function',id=idx,function=dict(name=name,arguments=kw))])

def build(row,i,c):
    contract,fp,src,broken,body,bug,check,probes=c
    rid=row['id']
    if i<152:
        # Read and edit exactly once, then add an executable replay of measured coordinates.
        test=fp.replace('.ts','.test.ts')
        name=src.split('function ')[1].split('(')[0]
        workflow=i%4
        q=(f'Fix {fp}. {contract} Inspect the file first. Use an exact edit and add {test} with numerical checks for forward and reverse scrubbing. '
           f'The reference at p={probes[3][0]} is {probes[3][1]}. '+
           ('Stop after the write.', 'Run the regression on the broken module before editing, then again after the fix.',
            'Read back the edited file before adding the test. Run the test with Node.',
            'Use the test-first workflow. Verify the original failure, then check the fix on disk.')[workflow])
        runcheck=f"import {{ {name} }} from './{Path(fp).name}';\n"+check
        def reply(idx,text):
            return dict(role='tool',tool_call_id=idx,content=text)
        write=[call('test','write_file',file_path=test,content=runcheck),reply('test','Created '+test)]
        edit=[call('repair','edit',file_path=fp,old_string=bug,new_string=body),reply('repair','Replaced one occurrence.')]
        inspect=[call('confirm','read_file',file_path=fp),reply('confirm',src)]
        red=[call('before','run_shell_command',command='node '+test),reply('before','Exit code 1')]
        green=[call('after','run_shell_command',command='node '+test),reply('after','Exit code 0')]
        start=[user(q),call('inspect','read_file',file_path=fp),reply('inspect',broken)]
        steps=[edit+write[:1],write+red+edit+green,edit+inspect+write+green,write+red+edit+inspect+green][workflow]
        if workflow:
            result=(f'Corrected {name} for the {Path(fp).stem} scene and added forward and reverse checks in {test}. '+
                    ('The Node regression failed before the edit and passed afterward.' if workflow!=2 else 'The new Node regression passed.'))
            steps.append(dict(role='assistant',content=result))
        return dict(id=rid,mode='instruct',pillar='motion_repair',tools=IDE_TOOLS,messages=start+steps)
    old=row['messages'][-1]['content'].split('</think>')[-1].strip()
    label=json.loads(old)['verdict'] if old.startswith('{') else 'FAIL'
    source=src if label=='PASS' else broken
    q=f'Review `{fp}` against the release contract. {contract} '
    finding=dict(file=fp,line=3,severity='blocker',evidence=bug.splitlines()[1].strip(),
                 title='Incorrect '+contract.split('Compute ')[1].split(' via ')[0],
                 impact=f'The rendered trajectory departs from the reference for {Path(fp).stem}.')
    if label=='ESCALATE':
        q+='Both the scene and its worker share the defective calculation. The worker duplicates this formula in an unavailable module. The fix must replace both copies with one shared module in the same change. A partial edit cannot ship. '
        finding['impact']+=f' Extract the calculation and migrate both {fp} and its worker atomically. Request the missing worker source.'
        obj=dict(PASS,verdict='ESCALATE',escalation_reason='multi_file_architecture',findings=[finding])
    elif label=='PASS':
        obj=PASS
    else:
        obj=dict(PASS,verdict='FAIL',findings=[finding],patches=[dict(file=fp,search=bug.splitlines()[1],replace=body.splitlines()[1],
            rationale=contract.split('Compute ')[1])],regression_test_patch=check)
    q+='Include executable TypeScript assertions for any local fix.\n'+fence('',source)
    if validate_auditor_response(obj) or (label=='FAIL' and apply_patch(q,obj)!=src):raise ValueError(rid)
    r=supervised(rid,q,json.dumps(obj),'ship_auditor')
    r['messages'].insert(0,dict(role='system',content=AUD+' Escalate incomplete cross-module migrations with multi_file_architecture and no patch.'))
    return r


def pairs(items):
    groups=[*items['tools'],*items['audit'],*items['ship_auditor']]
    for i,(row,c) in enumerate(zip(groups,list(cases())[:222],strict=True)):
        yield build(row,i,c),c

def exercise(items):
    counts={}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'tsconfig.json').write_text(json.dumps({'compilerOptions':dict(module='esnext',moduleResolution='bundler',
            target='es2023',allowImportingTsExtensions=True,strict=True,noEmit=True,types=[])}))
        for i,(r,c) in enumerate(pairs(items)):
            _,fp,src,bad,body,bug,check,probes=c
            m=r['messages']
            if 'tools' in r:
                label='edit'
                calls={m['tool_calls'][0]['id']:m['tool_calls'][0]['function']['arguments'] for m in r['messages'] if m.get('tool_calls')}
                read,edit,write=[calls[k] for k in ('inspect','repair','test')]
                if read['file_path']!=edit['file_path'] or read['file_path']!=fp or m[2]['content'].count(edit['old_string'])!=1 or m[2]['content'].replace(edit['old_string'],edit['new_string'])!=src:raise ValueError(i)
                test=write['content']
                if not test.endswith(check) or write['file_path']!=fp.replace('.ts','.test.ts'):raise ValueError(i)
            else:
                label=json.loads(m[-1]['content'])['verdict']
                test='import { '+src.split('function ')[1].split('(')[0]+" } from './"+Path(fp).name+"';\n"+check
            counts[label]=counts.get(label,0)+1
            for variant,code in [('correct',src),('defect',bad)]:
                path=root/str(i)/variant/Path(fp).parent
                path.mkdir(parents=True)
                (path/Path(fp).name).write_text(code)
                (path/(Path(fp).stem+'.test.ts')).write_text(test)
        import subprocess
        for i in range(152):
            rfile=list((root/str(i)/'correct').rglob('*.test.ts'))[0].relative_to(root/str(i)/'correct')
            for variant,status in [('correct',0),('defect',1)]:
                result=subprocess.run(['node',str(rfile)],cwd=root/str(i)/variant,capture_output=True,text=True,timeout=10)
                if result.returncode!=status or (status and 'Error: wrong ' not in result.stderr):raise ValueError((i,variant,result.stderr))
        run(root,WEB/'node_modules/.bin/tsc','--noEmit','--runExternalCode')
        (root/'run.mjs').write_text("""
import {globSync} from 'node:fs'
let failed=0, passed=0
for (const file of globSync('*/*/src/lib/*.test.ts')) {
  try { await import('./'+file) }
  catch (e) {
    if (!file.includes('/defect/') || !/^wrong \\w+ at /.test(e.message)) throw e
    failed++
    continue
  }
  if(file.includes('/defect/'))throw Error('surviving mutant '+file)
  passed++
}
console.log(JSON.stringify({failed,passed}))
""")
        rec=json.loads(run(root,'node','run.mjs'))
        if rec!={'failed':222,'passed':222}:raise ValueError(rec)
    return dict(labels=counts,passed=rec['passed'],caught=rec['failed'],distinct_vectors=222,probes=len(PROBES)*222)

