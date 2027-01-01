<script lang="ts">
  import { onMount } from 'svelte';
  import * as THREE from 'three';
  import { gsap } from 'gsap';
  let raised=$state(false);
  let surface:HTMLCanvasElement;
  let update=()=>{};
  onMount(()=>{
    const view=new THREE.WebGLRenderer({canvas:surface,alpha:true,antialias:true});
    const scene=new THREE.Scene();
    const camera=new THREE.PerspectiveCamera(33,1,.1,50);
    camera.position.set(4.2,4,7.8);
    camera.lookAt(0,.66,0);
    const sun=new THREE.DirectionalLight(0xfff5e6,2.6);
    sun.position.set(-3,6,2);
    scene.add(sun,new THREE.HemisphereLight(0xedfaff,0xb8a2af,1.85));
    const concrete=new THREE.MeshStandardMaterial({color:0x2e3742});
    const base=new THREE.Mesh(new THREE.BoxGeometry(4.6,.32,2.32),concrete);
    scene.add(base);
    const profile=new THREE.BoxGeometry(1.34,1,2);
    const steps=[0xf1761a,0xff9236,0xe96315].map((color,i)=>{
      const item=new THREE.Mesh(profile,new THREE.MeshStandardMaterial({color}));
      item.position.x=(i-1)*1.42;
      scene.add(item);
      return item;
    });
    const state={p:0};
    function draw(){
      steps.forEach((item,i)=>{
        item.scale.y=.18+state.p*.49*(i+1);
        item.position.y=.16+item.scale.y/2;
      });
      view.render(scene,camera);
    }
    const observer=new ResizeObserver(()=>{
      const w=surface.clientWidth,h=surface.clientHeight;
      if(!w||!h)return;
      camera.aspect=w/h;
      camera.zoom=Math.min(1,camera.aspect);
      camera.updateProjectionMatrix();
      view.setPixelRatio(Math.min(devicePixelRatio,2));
      view.setSize(w,h,false);
      draw();
    });
    observer.observe(surface);
    const reduce=matchMedia('(prefers-reduced-motion: reduce)');
    const animation=gsap.to(state,{p:1,duration:.6,ease:'power2.inOut',paused:true,onUpdate:draw});
    update=()=>{
      if(reduce.matches){animation.pause().progress(Number(raised));draw()}
      else if(raised)animation.play();
      else animation.reverse();
    };
    reduce.addEventListener('change',update);
    return ()=>{
      observer.disconnect();
      animation.kill();
      reduce.removeEventListener('change',update);
      steps.forEach(item=>item.material.dispose());
      profile.dispose();base.geometry.dispose();concrete.dispose();
      view.dispose();
    };
  });
</script>
<main>
  <header>INDUSTRIAL STUDIES &nbsp; / &nbsp; 03</header>
  <h1>Riser Set</h1>
  <div role="img" aria-label="Three orange platforms on a charcoal plinth"><canvas bind:this={surface} aria-hidden="true"></canvas></div>
  <footer>
    <button aria-pressed={raised} onclick={()=>{raised=!raised;update()}}>Raise steps</button>
    <output>{raised?'Stairs ready':'Level platform'}</output>
  </footer>
</main>
<style>
  main{background:#f4eee0;color:#242326;font:16px system-ui;max-width:54rem;margin:auto;padding:clamp(16px,3vw,36px)}
  header,output{font:700 12px ui-monospace,monospace;letter-spacing:.05em}
  h1{font-size:clamp(2.6rem,8vw,6rem);line-height:1;margin:.3em 0;letter-spacing:-.07em}
  canvas{width:100%;height:min(78vw,50vh);display:block;background:radial-gradient(ellipse at 50% 68%,#a59f9399,transparent 55%),#e3dece}
  footer{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-top:18px}
  button{padding:14px 18px;background:#242326;color:white;font:600 1rem system-ui;cursor:pointer;border:0}
  button:focus-visible{outline:3px solid #b43900;outline-offset:4px}
</style>
