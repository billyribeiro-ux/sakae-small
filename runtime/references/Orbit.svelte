<script lang="ts">
  let { title = 'Tidal lock' }: { title?: string } = $props()
  let surface = $state<HTMLCanvasElement>()
  let live = $state(false)
  let paused = $state(false)
  let phase = 0
  let resume = () => {}
  function toggle() {
    paused = !paused
    if (!paused) resume()
  }
  const poster = 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360"><defs><linearGradient id="t" x2=".2" y2="1"><stop stop-color="#ffe0a8"/><stop offset=".38" stop-color="#fb7143"/><stop offset="1" stop-color="#6c1b16"/></linearGradient></defs><g transform="rotate(-32 320 180)"><ellipse cx="320" cy="180" rx="156" ry="85" fill="none" stroke="url(#t)" stroke-width="52"/><circle cx="320" cy="180" r="32" fill="#ace5d4"/></g></svg>')
  const vertex = '#version 300 es\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0.,1.);}'
  const fragment = '#version 300 es\n'+String.raw`precision highp float;
uniform float t;
out vec4 color;
void main(){
  vec2 uv=(gl_FragCoord.xy-vec2(320.,180.))/180.;
  float a=.57+.22*sin(t), b=.93+.18*cos(t);
  vec2 q=mat2(cos(a),-sin(a),sin(a),cos(a))*uv;
  mat2 tilt=mat2(cos(b),-sin(b),sin(b),cos(b));
  vec3 base=vec3(.025,.085,.091)+.042*exp(-dot(q,q));
  vec3 c=base;
  float z=1.1;
  for(int i=0;i<42;i++){
    vec3 p=vec3(q,z);
    p.yz=tilt*p.yz;
    float radius=length(p.xy);
    vec3 d=p-vec3(.735*p.xy/max(radius,.0001),0.);
    float ring=length(d)-.155;
    float ball=length(p)-.189;
    float h=min(ring,ball);
    if(h<.001){
      vec3 n=normalize(ring<ball?d:p);
      n.yz=transpose(tilt)*n.yz;
      float l=max(0.,dot(n,normalize(vec3(-.3,.7,1.))));
      vec3 ink=ring<ball?vec3(1.,.37,.12):vec3(.55,.93,.84);
      c=ink*(.16+.8*l)+.54*pow(l,19.)+.12*pow(1.-max(n.z,0.),3.);
      break;
    }
    z-=h;
    if(z< -1.)break;
  }
  color=vec4(c,1.);
}`
  $effect(() => {
    const node = surface
    if (!node) return
    const media = window.matchMedia('(prefers-reduced-motion: reduce)')
    let release = () => {}
    function stop() { release(); release = () => {}; live = false }
    function start() {
      stop()
      if (!node || media.matches) return
      const gl = node.getContext('webgl2')
      if (!gl || gl.isContextLost()) return
      const program = gl.createProgram()
      if (!program) return
      let frame = 0
      release = () => {
        cancelAnimationFrame(frame)
        resume = () => {}
        gl.useProgram(null)
        gl.deleteProgram(program)
      }
      for (const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]] as const) {
        const shader = gl.createShader(type)
        if (!shader) return stop()
        gl.shaderSource(shader,source)
        gl.compileShader(shader)
        const ok = gl.getShaderParameter(shader,gl.COMPILE_STATUS)
        if (ok) gl.attachShader(program,shader)
        gl.deleteShader(shader)
        if (!ok) return stop()
      }
      gl.linkProgram(program)
      if (!gl.getProgramParameter(program,gl.LINK_STATUS)) return stop()
      gl.useProgram(program)
      const clock = gl.getUniformLocation(program,'t')
      let last = performance.now()
      function draw(now: number) {
        if (!gl) return
        if (!paused) phase += Math.min(60,now-last)*.00072
        last = now
        gl.uniform1f(clock,phase)
        gl.drawArrays(gl.TRIANGLES,0,3)
        live = true
        if (!paused) frame = requestAnimationFrame(draw)
      }
      resume = () => {
        cancelAnimationFrame(frame)
        last = performance.now()
        frame = requestAnimationFrame(draw)
      }
      resume()
    }
    const lost = (e: Event) => { e.preventDefault(); stop() }
    node.addEventListener('webglcontextlost',lost)
    node.addEventListener('webglcontextrestored',start)
    media.addEventListener('change',start)
    start()
    return () => {
      media.removeEventListener('change',start)
      node.removeEventListener('webglcontextlost',lost)
      node.removeEventListener('webglcontextrestored',start)
      stop()
    }
  })
</script>

<figure>
  <img src={poster} alt="A tilted copper ring with a mint satellite" hidden={live} />
  <canvas width="640" height="360" bind:this={surface} hidden={!live} aria-label="Copper orbit study"></canvas>
  <figcaption>
    <div><small>01 / ORBITAL STUDY</small><h2>{title}</h2></div>
    {#if live}<button type="button" onclick={toggle}>{paused ? 'Resume' : 'Pause'}</button>{/if}
  </figcaption>
</figure>

<style>
  figure {margin:0;background:oklch(19% .022 190);color:oklch(96% .014 80);font:1rem system-ui}
  canvas,img {width:100%;aspect-ratio:16/9;vertical-align:top}
  small {font: .72rem monospace;letter-spacing:.13em;color:oklch(84% .09 166)}
  h2 {font:400 clamp(2rem,5vw,4rem)/1 Georgia,serif;margin:.35rem 0 0;overflow-wrap:anywhere}
  figcaption {display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap;padding:clamp(1rem,4vw,3rem)}
  button {background:none;border:1px solid;border-radius:2rem;color:inherit;padding:.8rem 1.2rem;min-height:44px;cursor:pointer}
  button:focus-visible {outline:3px solid oklch(82% .15 52);outline-offset:4px}
</style>
