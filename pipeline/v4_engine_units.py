"""Small engine, ownership and timing contracts. Each test includes a failing edit."""
from dataclasses import dataclass
from v4_workshop_cases import Unit

@dataclass(frozen=True)
class Engine(Unit):
    code:str
    checks:tuple
    @property
    def source(self):return self.code.strip()

ENGINES=[]
def engine(name,brief,src,*checks):
    tests=tuple((k,good,bad,reason,assertion) for k,good,bad,reason,assertion in checks)
    ENGINES.append(Engine(name,'engine/'+name+'.ts',brief,tests,src,tuple(row[-1] for row in checks)))

engine('projection','Update an orthographic plan camera for a viewport, fixing vertical extent. Return false on invalid measurements without mutating it. Rebuild the projection immediately.',"""
import type { OrthographicCamera } from 'three'

export function fit(camera: OrthographicCamera, width:number, height:number, extent:number){
  if (![width,height,extent].every(v=>Number.isFinite(v)&&v>0))return false
  const top=extent/2
  const right=top*width/height
  if (!Number.isFinite(right)||top===0||right===0)return false
  Object.assign(camera,{top,bottom:-top,left:-right,right})
  camera.updateProjectionMatrix()
  return true
}""",
 ('aspect','top*width/height','top*height/width','Wide views compress horizontal geometry.',
  'const c=new THREE.OrthographicCamera(); m.fit(c,640,320,10); assert.deepEqual([c.left,c.right],[-10,10])'),
 ('matrix','camera.updateProjectionMatrix()','camera.updateMatrixWorld()','The frustum fields change while clip space uses the old projection.',
  'const c=new THREE.OrthographicCamera();m.fit(c,10,10,4);assert.equal(c.projectionMatrix.elements[5],.5);assert.equal(m.fit(c,0,5,4),false)'))

engine('ownership','Release owned resources across a Three.js subtree. Meshes can share geometry, array materials and diffuse maps. Respect a borrowed set, deduplicate by identity and detach the root. Do not dispose arbitrary external resources.',"""
import { Mesh, Texture, type Object3D } from 'three'

export function release(root:Object3D, borrowed:ReadonlySet<object>){
  const seen=new Set<object>()
  function retire(asset:{dispose:()=>void}){
    if(seen.has(asset)||borrowed.has(asset))return
    seen.add(asset)
    asset.dispose()
  }
  root.traverse(node=>{
    if(!(node instanceof Mesh))return
    retire(node.geometry)
    for(const material of Array.isArray(node.material)?node.material:[node.material]){
      if(material.map instanceof Texture)retire(material.map)
      retire(material)
    }
  })
  root.removeFromParent()
}""",
 ('shared','seen.has(asset)||borrowed.has(asset)','borrowed.has(asset)','Shared GPU resources receive duplicate disposal notifications.',
  'const g=new THREE.BoxGeometry(),s=new THREE.Scene(),t=new THREE.Texture(),p=new THREE.MeshBasicMaterial({map:t});s.add(new THREE.Mesh(g,p),new THREE.Mesh(g,[p,p]));let n=0;for(const x of [g,p,t])x.addEventListener("dispose",()=>n++);m.release(s,new Set());assert.equal(n,3)'),
 ('borrowed','||borrowed.has(asset)','||borrowed.has(root)','Borrowed textures are destroyed with the preview.',
  'const tex=new THREE.Texture(),s=new THREE.Scene(),c=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial({map:tex}));s.add(c);let gone=false;tex.addEventListener("dispose",()=>gone=true);m.release(c,new Set([tex]));assert.equal(gone,false);assert.equal(c.parent,null)'))

engine('instance','Repack active instance transforms, including a smaller next frame. Reject counts beyond backing storage before any writes. Recompute the bounds for frustum culling and invalidate the GPU buffer.',"""
import type {InstancedMesh,Matrix4} from 'three'
export function upload(mesh:InstancedMesh, transforms:readonly Matrix4[]){
  if(transforms.length>mesh.instanceMatrix.count)throw new RangeError('instance capacity')
  transforms.forEach((m,i)=>mesh.setMatrixAt(i,m))
  mesh.count=transforms.length
  mesh.instanceMatrix.needsUpdate=true
  mesh.computeBoundingSphere()
}""",
 ('shrink','mesh.count=transforms.length','mesh.count=mesh.instanceMatrix.count','Stale transforms remain visible after the scene shrinks.',
  'const a=new THREE.InstancedMesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial(),3);m.upload(a,[new THREE.Matrix4()]);assert.equal(a.count,1);assert.throws(()=>m.upload(a,Array(4).fill(new THREE.Matrix4())),RangeError)'),
 ('refresh','mesh.instanceMatrix.needsUpdate=true','mesh.instanceMatrix.needsUpdate=false','New matrices never reach the GPU.',
  'const a=new THREE.InstancedMesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial(),1); const v=a.instanceMatrix.version;m.upload(a,[new THREE.Matrix4().makeTranslation(9,0,0)]);assert.equal(a.instanceMatrix.version,v+1);assert.equal(a.boundingSphere.center.x,9)'))

engine('picking','Convert client coordinates to a camera ray through a CSS-scaled drawing surface. Ignore outside clicks and zero-area rectangles. Accept touch coordinates and invert the Y axis once.',"""
import {Raycaster, Vector2, type Camera} from 'three'
export function pointerRay(x:number,y:number,r:Pick<DOMRect,'left'|'top'|'width'|'height'>,camera:Camera){
  if(r.width<=0||r.height<=0)return null
  const u=(x-r.left)/r.width, v=(y-r.top)/r.height
  if(!(u>=0&&u<=1&&v>=0&&v<=1))return null
  const ray=new Raycaster()
  camera.updateWorldMatrix(true,false)
  ray.setFromCamera(new Vector2(2*u-1,1-2*v),camera)
  return ray.ray.clone()
}""",
 ('vertical','1-2*v','2*v-1','Pointer picks are reflected vertically.',
  'const c=new THREE.PerspectiveCamera(60,1);const r=m.pointerRay(110,20,{left:10,top:20,width:200,height:200},c);assert.ok(r.direction.y>0)'),
 ('offset','(x-r.left)/r.width','x/r.width','A surface inset produces a shifted ray.',
  'const c=new THREE.PerspectiveCamera(60,1);const r=m.pointerRay(200,80,{left:100,top:30,width:200,height:100},c);assert.equal(r.direction.x,0);assert.equal(m.pointerRay(1,2,{left:10,top:30,width:200,height:100},c),null)'))

engine('lens','Compute camera framing for a bounding sphere centered on the optical axis. Respect portrait viewports by using the narrower half-angle. Treat the FOV parameter as degrees.',"""
export function distance(radius:number,vertical:number,aspect:number){
  if(![radius,vertical,aspect].every(x=>x>0&&Number.isFinite(x))||vertical>=180)
    throw new RangeError('invalid lens')
  const half=vertical*Math.PI/360
  const narrow=Math.min(half,Math.atan(Math.tan(half)*aspect))
  return radius/Math.sin(narrow)
}""",
 ('portrait','Math.min(half','Math.max(half','Portrait orientation clips the sides of the sphere.',
  'const d=m.distance(1,90,.5);assert.ok(Math.abs(d-Math.sqrt(5))<1e-8)'),
 ('sphere','Math.sin(narrow)','Math.tan(narrow)','The formula fits a flat disk and cuts the sphere silhouette.',
  'assert.ok(Math.abs(m.distance(2,60,1)-4)<1e-9);assert.throws(()=>m.distance(1,180,1))'))

engine('scrollmap','Map scroll positions to an active chapter and local progress across unevenly spaced offsets. At an exact stop begin the next chapter. Hold endpoints and reject duplicate markers.',"""
export function chapter(stops:readonly number[], y:number){
  if(stops.length<2||!Number.isFinite(y)||stops.some((p,i)=>!Number.isFinite(p)||(i>0&&p<=stops[i-1])))
    throw new RangeError('invalid markers')
  let index=0
  while(index<stops.length-2&&stops[index+1]<=y)index++
  const raw=(y-stops[index])/(stops[index+1]-stops[index])
  return {index,t:Math.min(1,Math.max(0,raw))}
}""",
 ('boundary','stops[index+1]<=y','stops[index+1]<y','The previous chapter remains active at a snap point.',
  'assert.deepEqual(m.chapter([10,70,200],70),{index:1,t:0});assert.throws(()=>m.chapter([9,9],9))'),
 ('overscroll','Math.max(0,raw)','Math.min(1,raw)','Rubber-band overscroll extrapolates the motion path.',
  'assert.equal(m.chapter([40,100],-10).t,0);assert.equal(m.chapter([10,90,110],130).t,1)'))

engine('flipdelta','Return invert transforms for a first-to-last layout animation using top-left transform origins. Skip hidden boxes and honor the current reduced-motion preference.',"""
type Box=Pick<DOMRect,'x'|'y'|'width'|'height'>
export function invert(from:Box,to:Box,reduced:boolean){
  if(reduced||[from,to].some(r=>r.width<=0||r.height<=0))return null
  const dx=from.x-to.x,dy=from.y-to.y
  return [from.width/to.width,0,0,from.height/to.height,dx,dy]
}""",
 ('translation','from.x-to.x','to.x-from.x','The entering card starts on the opposite side.',
  'const a={x:40,y:0,width:20,height:30};assert.deepEqual(m.invert(a,{...a,x:60,width:40},false),[.5,0,0,1,-20,0])'),
 ('accessible','if(reduced||[from,to]','if(!reduced&&[from,to]','A reduced-motion layout still receives a transform.',
  'const a={x:1,y:1,width:3,height:5};assert.equal(m.invert(a,a,true),null);assert.equal(m.invert(a,{...a,width:0},false),null)'))

engine('settle','Write a refresh-rate independent exponential follower using a half-life in milliseconds. Handle tiny steps accurately and let reduced motion snap to the target.',"""
export function follow(start:number,goal:number,elapsed:number,halfLife:number,reduce=false){
  if(![start,goal,elapsed,halfLife].every(Number.isFinite)||halfLife<=0||elapsed<0)
    throw new RangeError('invalid timing')
  if(reduce)return goal
  const mix=-Math.expm1(-Math.LN2*elapsed/halfLife)
  return start*(1-mix)+goal*mix
}""",
 ('units','Math.LN2*elapsed/halfLife','Math.LN2*elapsed/(1000*halfLife)','The animation runs one thousand times too slowly.',
  'assert.equal(m.follow(0,10,100,100),5);assert.equal(m.follow(0,10,100,100,true),10)'),
 ('precision','-Math.expm1(-Math.LN2*elapsed/halfLife)','1-Math.exp(-Math.LN2*elapsed/halfLife)','Cancellation loses subframe movement.',
  'assert.ok(m.follow(0,1,1e-18,100)>0);assert.throws(()=>m.follow(0,1,-1,10))'))

