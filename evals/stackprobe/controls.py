"""Pre-inference positive and negative controls for the project-format panel."""
from probe import *

def fixtures(k):
    if k in reviews:
        path,_,_,v,_=reviews[k]
        clean=dict(verdict='PASS',escalation_reason=None,findings=[],patches=[],regression_test_patch=None)
        if v=='PASS':
            return json.dumps(clean),json.dumps(dict(clean,verdict='FAIL'))
        change=dict(verdict='FAIL',escalation_reason=None,findings=[dict(file=path,line=1,title='End included')],
                    patches=[dict(file=path,search='at<=end',replace='at<end')],
                    regression_test_patch='if(active(0,1,1)) throw Error("exclusive end");')
        return json.dumps(change),json.dumps(dict(change,regression_test_patch='void active(0,1,1);'))
    track,title,button,status,_=contracts[k]
    script='let on=$state(false);'
    body='<h1>'+title+'</h1><button onclick={()=>on=!on}>'+button+'</button><span role="status">{on?"'+status+'":""}</span>'
    if track=='layout':
        script='let box;'
        body=body[:body.index('<button')]+'<button onclick={()=>box.showModal()}>Ingredients</button><dialog bind:this={box} aria-label="List">Pear and thyme<button onclick={()=>box.close()}>OK</button></dialog>'
    elif track=='svelte':
        body=body[:body.index('<button')]+'<button onclick={()=>on=!on}>{on?"Resume":"Pause"}</button><span role="status">{on?"Paused":"Playing"}</span>'
    elif track=='motion':
        body+='<svg width="320" height="260"><rect width="110" height="120" y="30" style:transform={on?"translateX(160px)":"none"}/></svg><style>@media(prefers-reduced-motion:no-preference){rect{transition:transform .65s linear}}</style>'
    elif track=='3d':
        script+="""
import {onMount} from 'svelte';
import * as T from 'three';
let canvas,go=()=>{};
onMount(()=>{
 const r=new T.WebGLRenderer({canvas});r.setSize(326,326);
 const s=new T.Scene(),camera=new T.PerspectiveCamera(45,1,.1,80);
 camera.position.z=7;
 const blades=new T.Group();
 s.add(blades,new T.HemisphereLight(0xffffff,0xaaaaff,2));
 for(let i=0;i<3;i++){
 const b=new T.Mesh(new T.BoxGeometry(1.65,.36,.4),new T.MeshStandardMaterial({color:0xffb020}));
 b.rotation.z=i*2*Math.PI/3;
 b.position.set(1.11*Math.cos(b.rotation.z),1.11*Math.sin(b.rotation.z),0);
 blades.add(b)}
 r.render(s,camera);
 let raf=0;
 go=()=>{cancelAnimationFrame(raf);let start=performance.now(),from=blades.rotation.z,to=on?Math.PI/2:0;
 function tick(now){let p=matchMedia('(prefers-reduced-motion: reduce)').matches?1:Math.min(1,Math.max(0,now-start)/600);
 blades.rotation.z=from+(to-from)*p;r.render(s,camera);if(p<1)raf=requestAnimationFrame(tick)}
 tick(start)};
 return ()=>{cancelAnimationFrame(raf);r.dispose()}
});
"""
        body=body.replace('()=>on=!on','()=>{on=!on;go()}')+'<canvas bind:this={canvas}></canvas>'
    good='```svelte\n<script>'+script+'</script>'+body+'\n```'
    return good, good.replace('onclick=', 'oncontextmenu=')


if __name__=='__main__':
    folder=Path(sys.argv[1])/'stack'
    folder.mkdir(exist_ok=True)
    data=[]
    for k in [*reviews,*contracts]:
        for expected,src in zip([True,False],fixtures(k),strict=True):
            result=grade(k,src,folder/('good' if expected else 'bad'))
            print(k,expected,result['passed'],result['reason'][:110],flush=True)
            data.append(dict(id=k,expected=expected,source=sha(src.encode()),grade=result))
    (folder/'checks.json').write_text(json.dumps(data,indent=2)+'\n')
