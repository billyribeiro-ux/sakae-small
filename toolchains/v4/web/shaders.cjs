const { chromium }=require('playwright')
const fs=require('node:fs')
const assert=require('node:assert/strict')
async function main(){
 const programs=JSON.parse(fs.readFileSync(0,'utf8'))
 const browser=await chromium.launch({args:['--enable-unsafe-swiftshader']})
 try {
  const page=await browser.newPage()
  const results=await page.evaluate(programs=>{
    const canvas=document.createElement('canvas')
    const gl=canvas.getContext('webgl2',{preserveDrawingBuffer:true,antialias:false})
    if(!gl)throw Error('WebGL2 required')
    const compile=(type,src)=>{
      const shader=gl.createShader(type)
      gl.shaderSource(shader,src)
      gl.compileShader(shader)
      if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader))
      return shader
    }
    const vert=compile(gl.VERTEX_SHADER,'#version 300 es\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0.,1.);}')
    return programs.map(([id,src])=>{
      const fg=compile(gl.FRAGMENT_SHADER,src)
      const prog=gl.createProgram()
      gl.attachShader(prog,vert);gl.attachShader(prog,fg);gl.linkProgram(prog)
      if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog))
      gl.useProgram(prog)
      const result={id,frames:[]}
      for(const [w,h] of [[152,96],[96,152]]) {
        canvas.width=w;canvas.height=h
        gl.viewport(0,0,w,h)
        gl.uniform2f(gl.getUniformLocation(prog,'resolution'),w,h)
        const data=new Uint8Array(w*h*4)
        const frames=[]
        for(const t of [.11,1.39,.11]){
          gl.uniform1f(gl.getUniformLocation(prog,'phase'),t)
          gl.drawArrays(gl.TRIANGLES,0,3)
          gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data)
          let hot=0,hash=2166136261
          for(let i=0;i<data.length;i+=4){
            if(data[i]>110)hot++
            if(data[i+3]!==255)throw Error(id+' alpha')
            hash=Math.imul(hash^data[i],16777619)>>>0
          }
          if(hot<25||hot>=w*h*.94||gl.getError()!==gl.NO_ERROR)throw Error(id+' blank or invalid '+hot)
          frames.push(hash)
        }
        if(frames[0]===frames[1]||frames[0]!==frames[2])throw Error(id+' motion replay '+frames)
        result.frames.push(frames)
      }
      gl.deleteShader(fg);gl.deleteProgram(prog)
      return result
    })
  },programs)
  assert.equal(results.length,144)
  console.log(JSON.stringify({browser:browser.version(),results}))
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
