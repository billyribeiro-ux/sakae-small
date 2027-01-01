<script lang="ts">
  import { prefersReducedMotion } from 'svelte/motion';
  import { onMount } from 'svelte';
  let story: HTMLElement;
  let canvas: HTMLCanvasElement;
  let ready = $state(false);
  let failed = $state(false);
  let phase = $state(0);
  let graphite = $state(false);
  let yaw = $state(0);
  let held = false;
  let last = 0;
  let scroll = $state(0);
  const chapters = [
    ['Forma 35', 'A compact 35 mm camera with a tactile shutter and a fixed prime lens.'],
    ['Inside out', 'The focus ring moves along the lens axis. Each element keeps its own spacing.'],
    ['Prime glass', 'A coated front element, ribbed focus ring and aperture housing, in order.']
  ];
  function rotate(amount:number) { yaw = Math.max(-1.3, Math.min(1.3, yaw+amount)); }
  function go(i:number) {
    if(prefersReducedMotion.current || failed || window.innerHeight<=670) { phase=i; return; }
    const offset=story.getBoundingClientRect().top + window.scrollY;
    window.scrollTo({top:offset+(story.offsetHeight-window.innerHeight)*i/2,behavior:'smooth'});
  }
  onMount(()=>{
    let gone=false;
    let dispose=()=>{};
    const init=async()=>{
      const [T,{RoundedBoxGeometry},{RoomEnvironment},{gsap},{ScrollTrigger}] = await Promise.all([
        import('three'),import('three/addons/geometries/RoundedBoxGeometry.js'),
        import('three/addons/environments/RoomEnvironment.js'),import('gsap'),import('gsap/ScrollTrigger')]);
      if(gone) return;
      const renderer = new T.WebGLRenderer({canvas,alpha:true,antialias:true});
      renderer.setPixelRatio(Math.min(1.75,window.devicePixelRatio));
      renderer.toneMapping=T.ACESFilmicToneMapping;
      renderer.toneMappingExposure=1.12;
      const scene=new T.Scene();
      const pmrem=new T.PMREMGenerator(renderer);
      const room=new RoomEnvironment();
      const environment=pmrem.fromScene(room,0.04);
      scene.environment=environment.texture;
      room.dispose(); pmrem.dispose();
      const eye=new T.PerspectiveCamera(31,1,.1,70);
      const camera=new T.Group();
      scene.add(camera);
      const key=new T.DirectionalLight(0xfff5dc,2.5);
      key.position.set(2,6,2);scene.add(key);
      const mat=(color:number,metalness=.45,roughness=.32)=>new T.MeshStandardMaterial({color,metalness,roughness});
      const silver=mat(0xdedbd1,.84,.22), black=mat(0x141416,.6,.3), grip=mat(0x232326,.1,.78);
      const vermilion=mat(0xff3905,.18,.3), ivory=mat(0xfff2d1), glass=mat(0x0b2347,.85,.075);
      function add(parent:InstanceType<typeof T.Group>, shape:import('three').BufferGeometry, material:InstanceType<typeof T.Material>, x:number,y:number,z:number) {
        const mesh=new T.Mesh(shape,material); mesh.position.set(x,y,z);parent.add(mesh);return mesh;
      }
      function box(w:number,h:number,d:number,x:number,y:number,z:number,m=black,r=.05) {
        return add(camera,new RoundedBoxGeometry(w,h,d,3,r),m,x,y,z);
      }
      box(4.1,2.44,1.26,0,0,0,silver,.23);
      box(4.13,1.74,1.29,0,-.19,0,grip,.15);
      box(.86,1.76,.59,-1.65,-.18,.57,grip,.21);
      for(let i=0;i<19;i++) box(.019,1.56,.05,-1.91+i*.03,-.18,.856,black,.008);
      box(.87,.39,.1,1.4,.925,.61,black);
      box(.66,.26,.07,1.4,.925,.67,glass);
      box(.12,.23,.05,1.21,.925,.72,silver,.02);
      box(.47,.3,.07,-.92,.93,.63,black);
      for(let i=0;i<9;i++) box(.029,.22,.025,-1.104+i*.046,.93,.676,ivory,.006);
      for(const [x,w] of [[-1.35,.69],[1.36,.82],[.67,.36]]) {
        box(w,.18,.68,x,1.27,0,black,.085);
        for(let i=0;i<14;i++) box(.012,.13,.04,x-w*.42+i*w*.064,1.27,.33,silver,.003);
      }
      box(.42,.13,.44,-1.35,1.395,0,vermilion,.061);
      box(.4,.11,.05,1.58,.42,.65,vermilion,.04);
      const parts=Array.from({length:5},()=>{
        const group=new T.Group();camera.add(group);group.position.set(.12,-.17,0);return group;
      });
      function ring(i:number,r:number,t:number,z:number,m=black) {
        return add(parts[i],new T.TorusGeometry(r,t,12,80),m,0,0,z);
      }
      function disk(i:number,r:number,d:number,z:number,m=black) {
        const mesh=add(parts[i],new T.CylinderGeometry(r,r,d,80),m,0,0,z);
        mesh.rotation.x=Math.PI/2;return mesh;
      }
      disk(0,1.04,.22,0,silver);disk(0,.98,.26,.04);ring(0,.89,.03,.19,vermilion);
      disk(1,.915,.2,0);ring(1,.91,.017,.11,silver);ring(1,.76,.06,.1);
      ring(2,.751,.136,0);ring(2,.801,.037,.146,silver);
      const teeth=new T.InstancedMesh(new T.BoxGeometry(.018,.06,.23),black,104);
      const matrix=new T.Matrix4();
      for(let i=0;i<104;i++) {
        const angle=i*Math.PI/52;
        matrix.makeRotationZ(-angle).setPosition(.871*Math.sin(angle),.871*Math.cos(angle),0);
        teeth.setMatrixAt(i,matrix);
      }
      parts[2].add(teeth);
      ring(3,.63,.11,0);ring(3,.545,.035,.09,silver);
      const lens=add(parts[3],new T.SphereGeometry(.53,56,32),glass,0,0,0);lens.scale.z=.4;
      ring(4,.632,.102,0);ring(4,.56,.019,.082,black);ring(4,.716,.012,.05,silver);
      const starts=[.72,1,1.25,1.49,1.62];
      let frame=0;
      let visible=true;
      const bounds = new T.Box3(), tmp = new T.Box3();
      const pv = new T.Matrix4(), mvp = new T.Matrix4();
      function fit() {
        eye.zoom=1;
        eye.clearViewOffset();
        eye.updateMatrixWorld();
        camera.updateMatrixWorld(true);
        pv.multiplyMatrices(eye.projectionMatrix,eye.matrixWorldInverse);
        bounds.makeEmpty();
        camera.traverse(mesh=>{
          if(!(mesh instanceof T.Mesh)) return;
          const source=mesh instanceof T.InstancedMesh ? mesh : mesh.geometry;
          if(!source.boundingBox) source.computeBoundingBox();
          mvp.multiplyMatrices(pv,mesh.matrixWorld);
          bounds.union(tmp.copy(source.boundingBox).applyMatrix4(mvp));
        });
        const w=bounds.max.x-bounds.min.x, h=bounds.max.y-bounds.min.y;
        const zoom=Math.min(1.84/w,1.41/h);
        eye.zoom=zoom;
        const dx=(bounds.max.x+bounds.min.x)*zoom/4;
        const dy=(bounds.max.y+bounds.min.y)*zoom/4;
        eye.setViewOffset(canvas.width,canvas.height,dx*canvas.width,(-dy-.035)*canvas.height,canvas.width,canvas.height);
        canvas.dataset.fit=String(Math.max(w*zoom/2,h*zoom/2+.07));
      }
      function draw() {
        frame=0;
        if(!visible || gone) return;
        const p=prefersReducedMotion.current || window.innerHeight<=670 ? phase/2 : scroll;
        const eased=p*p*(3-2*p);
        camera.rotation.set(.26+.09*eased,-.48-.68*eased+yaw,-.095+.18*eased);
        camera.position.set(0,0,0);
        silver.color.setHex(graphite?0x39393f:0xdedbd1);
        parts.forEach((part,i)=>{
          part.position.z=starts[i]+eased*i*.62;
          part.rotation.z=eased*i*.43;
        });
        fit();
        canvas.dataset.lens=parts[4].position.z.toFixed(3);
        canvas.dataset.yaw=camera.rotation.y.toFixed(3);
        renderer.render(scene,eye);
        ready=true;
      }
      function schedule(){if(!gone && !frame && visible) frame=requestAnimationFrame(draw)}
      const resize=new ResizeObserver(()=>{
        const {clientWidth:w,clientHeight:h}=canvas;
        if(!w||!h)return;
        renderer.setSize(w,h,false);
        eye.aspect=w/h;
        eye.position.z=Math.max(8.65,11.65/eye.aspect);
        eye.updateProjectionMatrix();schedule();
      });
      resize.observe(canvas);
      const watch=new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;schedule()});
      watch.observe(canvas);
      gsap.registerPlugin(ScrollTrigger);
      const media=gsap.matchMedia();
      media.add('(prefers-reduced-motion: no-preference) and (min-height:671px)',()=>{
        const trigger=ScrollTrigger.create({trigger:story,start:'top top',end:'bottom bottom',invalidateOnRefresh:true,
          onUpdate:self=>{scroll=self.progress;phase=Math.round(scroll*2);schedule()}});
        return ()=>trigger.kill();
      });
      const stop=$effect.root(()=>{
        $effect(()=>{void graphite;void yaw;void phase;void prefersReducedMotion.current;schedule()});
      });
      dispose=()=>{
        stop();media.revert();watch.disconnect();resize.disconnect();cancelAnimationFrame(frame);
        const assets=new Set<{dispose():void}>();
        camera.traverse(obj=>{if(obj instanceof T.Mesh) {
          assets.add(obj.geometry);assets.add(obj.material);
          if(obj instanceof T.InstancedMesh) assets.add(obj);
        }});
        for(const item of assets) item.dispose();
        environment.dispose();renderer.dispose();
      };
    };
    init().catch(()=>{if(!gone)failed=true});
    return ()=>{gone=true;dispose()};
  });
</script>

<section class={["optic",{failed}]} bind:this={story} aria-label="Forma camera">
  <div class="studio">
    <header><strong><i></i> Forma</strong><span>Optical instruments</span></header>
    <div class="stage">
      <div class="copy">
        <small>F–35 &nbsp; / &nbsp; 0{phase+1} — 03</small>
        {#key phase}
          <div class="label"><h2>{chapters[phase][0]}</h2><p>{chapters[phase][1]}</p></div>
        {/key}
        <div class="variants">
          <button type="button" aria-pressed={!graphite} onclick={()=>graphite=false}>Silver</button>
          <button type="button" aria-pressed={graphite} onclick={()=>graphite=true}>Graphite</button>
        </div>
      </div>
      <div class="viewer">
        <canvas bind:this={canvas} aria-label="Interactive 3D camera" class={{ready}}
          onpointerdown={(e)=>{canvas.setPointerCapture(e.pointerId);last=e.clientX;held=true}}
          onpointermove={(e)=>{if(held){rotate((e.clientX-last)*.008);last=e.clientX}}}
          onlostpointercapture={()=>held=false}></canvas>
        {#if !ready}<p role="status">{failed?'3D unavailable. Forma 35 has a 35 mm fixed lens.':'Loading optics…'}</p>{/if}
        {#if ready}<div class="orbit">
          <button aria-label="Rotate left" type="button" onclick={()=>rotate(-.18)}>←</button>
          <button type="button" onclick={()=>yaw=0}>Reset view</button>
          <button aria-label="Rotate right" type="button" onclick={()=>rotate(.18)}>→</button>
        </div>{/if}
      </div>
    </div>
    <nav aria-label="Camera details">
      {#each ['Body','Assembly','Optics'] as name,i}
        <button type="button" onclick={()=>go(i)} aria-pressed={phase===i}><span>0{i+1}</span> {name}</button>
      {/each}
    </nav>
  </div>
</section>
<style>
  .optic {height:270svh;background:#e3e2dc;color:#191a1a;font:1rem/1.45 system-ui,sans-serif}
  .studio {height:100svh;min-height:42rem;position:sticky;top:0;padding:0 5%;box-sizing:border-box;display:grid;grid-template-rows:auto 1fr auto}
  header,strong,nav,.variants,.orbit {display:flex;align-items:center}
  header {padding-block:1.25rem;justify-content:space-between;border-bottom:1px solid #17191a50}
  strong {font-size:1.7rem;font-weight:750;letter-spacing:-.065em;gap:.55rem}
  i {width:1.25rem;aspect-ratio:1;background:#eb4719;border-radius:50%;box-shadow:inset 0 0 0 5px #eb4719,inset 0 0 0 7px #e3e2dc}
  header span,small,nav,button {font:600 .78rem ui-monospace,monospace;text-transform:uppercase;letter-spacing:.045em}
  .stage {display:grid;grid-template-columns:36% 64%;align-items:center}
  .copy {z-index:1}
  h2 {margin:1rem 0 1.3rem;font-size:clamp(3rem,7vw,7rem);font-weight:570;letter-spacing:-.055em;line-height:.94;max-width:6ch}
  p {color:#444645;max-width:27ch}
  .viewer {position:relative;width:100%;height:100%;min-height:0;isolation:isolate}
  .viewer:before {content:'';position:absolute;inset:73% 22% 21%;background:#372d24;filter:blur(1.4rem);opacity:.31;border-radius:100%;z-index:-1}
  .viewer p {position:absolute;inset:40% auto auto 30%}
  canvas {position:absolute;inset:0;width:100%;height:100%;touch-action:pan-y;cursor:grab}
  canvas:active {cursor:grabbing}
  button {background:none;color:inherit;cursor:pointer;border:0;min-height:44px}
  button:focus-visible {outline:3px solid #bd3109;outline-offset:3px}
  .variants {gap:.6rem;margin-top:1.5rem}
  .variants button {border-radius:3rem;padding:.8rem 1.2rem;border:1px solid #82827c}
  .variants button[aria-pressed=true] {background:#191a1a;color:white;border-color:#191a1a}
  .orbit {position:absolute;bottom:6%;left:50%;transform:translateX(-50%);gap:.7rem;white-space:nowrap}
  .orbit button:not(:nth-child(2)) {font-size:1.3rem;min-width:44px;border-radius:50%;border:1px solid #82827c}
  nav {gap:1rem;padding-bottom:1.25rem}
  nav button {text-align:left;flex:1;border-top:2px solid #17191a33;padding:.8rem 0}
  nav button[aria-pressed=true] {border-color:#d6370c}
  nav span {margin-right:.7rem;color:#983016}
  @media(max-width:760px) {
    .stage {grid-template-columns:100%;grid-template-rows:auto 1fr}
    header {padding-block:.5rem}
    header span,nav button {font-size:.68rem}
    .copy {padding-top:1.3rem}
    h2 {max-width:none;font-size:clamp(2.25rem,10vw,3rem);margin:.4rem 0}
    .copy p {margin:.65rem 0;font-size:.875rem;max-width:40ch}
    .variants {margin-top:.6rem}
    .orbit {bottom:0}
    .viewer {min-height:16rem}
    nav {padding-bottom:.4rem;gap:.6rem;margin-top:1rem}
    nav span {display:block}
  }
  @media (prefers-reduced-motion:no-preference) {
    .label {animation:enter .4s ease-out both}
    @keyframes enter {from {opacity:0;transform:translateY(12px)}}
  }
  @media (prefers-reduced-motion:reduce),(max-height:670px) {.optic {height:auto}.studio {position:relative}}
  .failed {height:auto}
</style>
