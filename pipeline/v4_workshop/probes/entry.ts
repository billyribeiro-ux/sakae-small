import { mount, unmount } from 'svelte'
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { Flip } from 'gsap/Flip'
import Lenis from 'lenis'
import * as three from 'three'
import * as world from 'three/webgpu'
import { cases } from './cases.ts'
const probe:any={alloc:{},disposals:{},failures:[],frames:0,draws:0,flip:0,clock:[],transitions:0,instances:0}
const root=window as any
root.probe=probe
for(const [name,cls] of Object.entries({mesh:three.InstancedMesh,shape:three.IcosahedronGeometry,surface:three.MeshStandardMaterial,
    knot:world.TorusKnotGeometry,pigment:world.MeshBasicNodeMaterial,renderer:world.WebGPURenderer})){
  const proto:any=cls.prototype
  const old=proto.dispose
  proto.dispose=function(...args:any[]){probe.disposals[name]=(probe.disposals[name]||0)+1;return old.apply(this,args)}
}
const draw=WebGL2RenderingContext.prototype
for (const api of ['drawElements','drawArrays','drawElementsInstanced','drawArraysInstanced'] as const){
  const raw=(draw as any)[api]
  ;(draw as any)[api]=function(...args:any[]){
    const output=raw.apply(this,args)
    probe.draws++
    if(api.endsWith('Instanced'))probe.instances=args.at(-1)
    if(!probe.varied && this.getParameter(this.FRAMEBUFFER_BINDING)===null){
      const w=this.drawingBufferWidth,h=this.drawingBufferHeight
      const pixels=new Uint8Array(w*h*4)
      this.readPixels(0,0,w,h,this.RGBA,this.UNSIGNED_BYTE,pixels)
      if(pixels.some((v,i)=>v!==pixels[i%4]))probe.varied=true
    }
    return output
  }
}
const original=Flip.from
;(Flip as any).from=function(...args:any[]){probe.flip++;return (original as any).apply(this,args)}
const listen=Lenis.prototype.on
;(Lenis.prototype as any).on=function(...args:any[]){
  if(!this.instrumented){
    this.instrumented=true
    const advance=this.raf
    this.raf=(time:number)=>{
      if(probe.clock.length<400)probe.clock.push([time,gsap.ticker.time])
      return advance(time)
    }
  }
  return (listen as any).apply(this,args)
}
const destroy=Lenis.prototype.destroy
Lenis.prototype.destroy=function(){probe.destroyed=(probe.destroyed||0)+1;return destroy.call(this)}
if(document.startViewTransition){
  const transition=document.startViewTransition.bind(document)
  ;(document as any).startViewTransition=(fn:any)=>{probe.transitions++;return transition(fn)}
}
const key=new URL(location.href).searchParams.get('case') as keyof typeof cases
const instance=mount(cases[key],{target:document.querySelector('#work')!})
root.stop=async()=>{await unmount(instance);await new Promise(r=>setTimeout(r,100))
  probe.triggers=ScrollTrigger.getAll().length
  probe.active=gsap.globalTimeline.getChildren().filter(t=>t.isActive()).length
}
root.ready=true
