<script lang="ts">
  import {onMount} from 'svelte'
  import {WebGPURenderer,Mesh,Scene,PerspectiveCamera,TorusKnotGeometry,MeshBasicNodeMaterial} from 'three/webgpu'
  import {color,mix,normalView,uniform,sin,positionLocal} from 'three/tsl'

  let host: HTMLCanvasElement
  let status = $state('Preparing study')
  let cool=$state(false)
  const hue=uniform(0)
  let invalidate=()=>{}
  onMount(()=>{
    let closed=false
    let dispose=()=>{}
    const renderer=new WebGPURenderer({canvas:host,alpha:true,antialias:true,forceWebGL:true})
    async function init(){
      await renderer.init()
      if(closed){ renderer.dispose(); return }
      const scene=new Scene()
      const camera=new PerspectiveCamera(39,1,.1,30)
      camera.position.z=6.7
      const material=new MeshBasicNodeMaterial()
      const groove=sin(positionLocal.y.mul(18).add(positionLocal.x.mul(4))).mul(.22).add(.72)
      const pigment=mix(color(0xe13016),color(0x104dba),hue)
      const edge=normalView.z.abs().oneMinus().pow(2)
      material.colorNode=mix(pigment.mul(groove),color(0xffecc6),edge)
      const form=new TorusKnotGeometry(1.04,.34,192,24,2,3)
      const mesh=new Mesh(form,material)
      scene.add(mesh)
      const paint=()=>{
        const w=host.clientWidth,h=host.clientHeight
        if(!w||!h)return
        renderer.setSize(w,h,false)
        camera.aspect=w/h
        camera.position.z=6.7/Math.min(1,w/h)
        camera.updateProjectionMatrix()
        renderer.render(scene,camera)
      }
      const resize=new ResizeObserver(paint)
      dispose=()=>{
        invalidate=()=>{}
        resize.disconnect()
        scene.remove(mesh)
        form.dispose()
        material.dispose()
        renderer.dispose()
        dispose=()=>{}
      }
      invalidate=paint
      resize.observe(host)
      paint()
      status='Ready'
    }
    void init().catch(()=>{dispose(); if(!closed)status='Preview unavailable'})
    return ()=>{closed=true;dispose()}
  })
  function invert(){
    cool=!cool
    hue.value=cool?1:0
    invalidate()
  }
</script>

<section>
  <h1>Mineral index</h1>
  <canvas bind:this={host} aria-label="Interwoven knot with fine striations"></canvas>
  <div><span role="status">{status}</span>
    <button type="button" aria-pressed={cool} disabled={status!=='Ready'} onclick={invert}>Cobalt glaze</button>
  </div>
</section>
<style>
  section{min-height:100svh;display:flex;flex-direction:column;background:#f8efde;color:#261b16;padding:clamp(1rem,5vw,4rem);font:1rem system-ui}
  canvas{width:100%;height:58svh;flex-grow:1;min-height:0;display:block}
  h1{font:bold clamp(2rem,8vw,7rem)/1 Georgia,serif;letter-spacing:-.06em;margin:0}
  div{display:flex;border-top:1px solid;justify-content:space-between;padding-top:1rem;align-items:center}
  button{min-height:46px;background:#241a17;color:white;border:none;padding-inline:1rem;font:inherit}
  button[aria-pressed=true]{background:#104dba}
  button:focus-visible{outline:3px solid #104dba;outline-offset:4px}
</style>
