// Compare actual geometry with the fixed renderer's frustum at 21 positions in its path.
const fs=require('node:fs'),path=require('node:path')
async function main(){
const T=await import(require('node:url').pathToFileURL(path.resolve(__dirname,'../../toolchains/v4/web/node_modules/three/build/three.module.js')).href)
const eye=new T.PerspectiveCamera(35,16/9,.1,80)
eye.position.set(4,3.3,10);eye.lookAt(0,0,0);eye.updateMatrixWorld()
const rad=x=>x*Math.PI/180
const point=(x,y,z)=>new T.Vector3(x,y,z)
function vertices(row,mesh){
  const [type,...args]=row
  if(mesh){
    const rot=Array.isArray(args.at(-1))?args.pop():[0,0,0]
    args.pop()
    const [x,y,z,...d]=args
    const g=type==='box'?new T.BoxGeometry(...d):type==='sphere'?new T.SphereGeometry(d[0],40,26):
      type==='cone'?new T.ConeGeometry(...d,48):new T.CylinderGeometry(d[0],d[0],d[1],48)
    const p=g.getAttribute('position')
    const r=new T.Euler(...rot.map(rad))
    return Array.from({length:p.count},(_,i)=>point(0,0,0).fromBufferAttribute(p,i).applyEuler(r).add(point(x,y,z)))
  }
  const [x,y,u,v,a,b]=args
  if(type==='triangle')return [point(x,y,0),point(u,v,0),point(a,b,0)]
  if(type==='rect')return [point(x,y,0),point(x+u,y,0),point(x,y+v,0),point(x+u,y+v,0)]
  if(type==='line')return [point(x,y,0),point(u,v,0)]
  return Array.from({length:64},(_,i)=>point(x+u*Math.cos(i*Math.PI/32),y+(type==='circle'?u:v)*Math.sin(i*Math.PI/32),0))
}
function measure(s){
  const mesh=s.start.length===3,issues=[]
  const seen=new Set()
  for(const shape of [...s.moving]){
    let data=shape.filter((v,i)=>i===0||typeof v!=='string')
    if(shape[0]==='triangle')data=['triangle',...[[shape[1],shape[2]],[shape[3],shape[4]],[shape[5],shape[6]]].sort()]
    const key=JSON.stringify(data)
    if(seen.has(key))issues.push('Duplicate moving geometry. Remove coincident parts and give each part a distinct position or size.')
    seen.add(key)
  }
  const points=s.moving.flatMap(row=>vertices(row,mesh))
  let excess=0
  for(let i=0;i<=20;i++){
    const t=i/20
    const pos=point(...s.start.map((n,k)=>n+t*(s.end[k]-n)))
    const rot=new T.Euler(...(mesh?s.degrees:[0,0,s.degrees]).map(v=>t*rad(v)))
    for(const v of points){
      const q=v.clone().applyEuler(rot).add(pos)
      if(mesh)q.project(eye)
      else q.set(q.x/240-1,q.y/135-1,0)
      excess=Math.max(excess,Math.abs(q.x)-1,Math.abs(q.y)-1,Math.abs(q.z)-1)
    }
  }
  if(excess>.005)issues.push('Moving subject crosses the frame. Reduce travel or part dimensions and keep the full path in the central image area.')
  return {excess,issues:[...new Set(issues)]}
}
const input=JSON.parse(fs.readFileSync(0,'utf8'))
console.log(JSON.stringify(input.map(measure)))

}
main().catch(err=>{console.error(err);process.exitCode=1})
