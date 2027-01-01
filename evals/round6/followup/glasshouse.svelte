<script lang="ts">
  import { onMount } from 'svelte';
  import { gsap } from 'gsap';
  import * as T from 'three';

  let open=$state(false);
  let screen:HTMLCanvasElement;
  let update=()=>{};

  onMount(()=>{
    const renderer=new T.WebGLRenderer({canvas:screen,alpha:true,antialias:true});
    const scene=new T.Scene();
    const camera=new T.PerspectiveCamera(34,1,.1,42);
    camera.position.set(4.95,3.85,8.7);
    camera.lookAt(0,1.22,0);
    const sun=new T.DirectionalLight(0xfff0d5,2.7);
    sun.position.set(4,6,3);
    scene.add(sun,new T.HemisphereLight(0xf0faff,0x99b79e,1.7));
    const box=new T.BoxGeometry();
    const materials=new Map<number,T.MeshStandardMaterial>();
    function piece(c:number,w:number,h:number,d:number,x:number,y:number,z:number){
      let material=materials.get(c);
      if(!material){
        material=new T.MeshStandardMaterial({color:c,roughness:.53});
        materials.set(c,material);
      }
      const part=new T.Mesh(box,material);
      part.scale.set(w,h,d);
      part.position.set(x,y,z);
      scene.add(part);
      return part;
    }
    const trim=0xfff3d4;
    piece(0x9b7864,5.1,.31,3.73,0,-.19,0);
    piece(0x154938,4,2,.12,0,1,-1.4);
    for(const side of [-1,1]){
      piece(0x27916b,.12,2,2.8,side*2,1,0);
      piece(0x27785a,1.28,2,.12,side*1.36,1,1.43);
      for(const z of [-1.41,0,1.41])piece(trim,.14,2.12,.15,side*2.02,1,z);
      piece(trim,.14,2.12,.21,side*.74,1,1.43);
      piece(0xcbecd1,2.31,.14,3.22,side*1.02,2.48,0).rotation.z=-side*.43;
      for (const z of [-1.57,0,1.57])piece(trim,2.4,.15,.14,side*1.02,2.53,z).rotation.z=-side*.43;
    }
    piece(trim,4.28,.16,.17,0,2,1.49);
    piece(trim,.15,.16,3.27,0,3,0);
    const door=piece(0xffc415,1.46,1.91,.13,0,.95,1.66);
    const handle=piece(0x19291e,.09,.34,.14,.54,.95,1.78);
    const slide={x:0};
    function draw(){
      door.position.x=slide.x;
      handle.position.x=slide.x+.54;
      renderer.render(scene,camera);
    }
    const ro=new ResizeObserver(()=>{
      const w=screen.clientWidth,h=screen.clientHeight;
      if(!w||!h)return;
      renderer.setPixelRatio(Math.min(devicePixelRatio,2));
      renderer.setSize(w,h,false);
      camera.aspect=w/h;
      camera.zoom=Math.min(1,camera.aspect);
      camera.updateProjectionMatrix();
      draw();
    });
    ro.observe(screen);
    const motion=gsap.to(slide,{x:-1.6,duration:.6,paused:true,ease:'power1.inOut',onUpdate:draw});
    const quiet=matchMedia('(prefers-reduced-motion: reduce)');
    update=()=>{
      if(quiet.matches){motion.pause().progress(+open);draw()}
      else if(open)motion.play();
      else motion.reverse();
    };
    quiet.addEventListener('change',update);
    return ()=>{
      quiet.removeEventListener('change',update);
      motion.kill();
      ro.disconnect();
      box.dispose();
      materials.forEach(m=>m.dispose());
      renderer.dispose();
    };
  });
</script>
<main>
  <p>FIELD STATION / HOUSE 07</p>
  <h1>Greenhouse</h1>
  <div role="img" aria-label="Green glasshouse with yellow sliding door"><canvas bind:this={screen} aria-hidden="true"></canvas></div>
  <footer><button aria-pressed={open} onclick={()=>{open=!open; update()}}>Slide door</button><output>{open?'Door parked':'Closed'}</output></footer>
</main>
<style>
  main{background:#f0eedc;color:#164533;max-width:54rem;padding:clamp(16px,4vw,46px);margin:auto;font:600 1rem system-ui}
  h1{font:500 clamp(2.5rem,8vw,6rem)/1 Georgia;letter-spacing:-.06em;margin:.3em 0}
  p,output{font:700 .85rem monospace}
  canvas{display:block;width:100%;height:min(84vw,55vh);background:radial-gradient(ellipse at 50% 77%,#8e977c,transparent 52%),#dee6ce}
  footer{margin-top:16px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
  button{background:#154532;color:white;border:0;cursor:pointer;font:inherit;padding:14px 21px;border-radius:32px}
  button:focus-visible{outline:3px solid #593e00;outline-offset:3px}
</style>
