const {chromium,webkit}=require('playwright')
const {pathToFileURL}=require('node:url')
const fs=require('node:fs')
const cases=JSON.parse(fs.readFileSync(0,'utf8'))
async function check(browserType){
 const browser=await browserType.launch(browserType===chromium?{args:['--enable-unsafe-webgpu','--enable-unsafe-swiftshader','--use-angle=swiftshader']}: {})
 try{
  const p=await browser.newPage({offline:true})
  await p.goto(pathToFileURL(__filename).href)
  const metrics=await p.evaluate(async({inputs,examples})=>{
   const adapter=await navigator.gpu.requestAdapter()
   if(!adapter)throw Error('no adapter')
   const device=await adapter.requestDevice()
   const faults=[]
   device.addEventListener('uncapturederror',e=>faults.push(e.error.message))
   const {STORAGE,COPY_SRC,COPY_DST,MAP_READ}=GPUBufferUsage
   const size=inputs.length*4
   const input=device.createBuffer({size,usage:STORAGE|COPY_DST})
   const output=device.createBuffer({size:size+16,usage:STORAGE|COPY_DST|COPY_SRC})
   const staging=device.createBuffer({size:size+16,usage:MAP_READ|COPY_DST})
   device.queue.writeBuffer(input,0,new Float32Array(inputs))
   let checked=0,detected=0,worst=0,minBroken=Infinity,worstPlain=0
   const failures=[]
   for(const {good,bad,expected,id} of examples){
    for(const code of [good,bad]){
     device.pushErrorScope('validation')
     const shader=device.createShaderModule({code})
     const issues=(await shader.getCompilationInfo()).messages
     if(issues.length)throw Error(id+' '+issues[0].message)
     const pipe=await device.createComputePipelineAsync({layout:'auto',compute:{module:shader,entryPoint:'deform'}})
     const group=device.createBindGroup({layout:pipe.getBindGroupLayout(0),entries:[input,output].map((buffer,binding)=>({binding,resource:{buffer}}))})
     device.queue.writeBuffer(output,0,new Float32Array(inputs.length+4).fill(-99))
     const cmd=device.createCommandEncoder()
     const pass=cmd.beginComputePass()
     pass.setPipeline(pipe);pass.setBindGroup(0,group);pass.dispatchWorkgroups(Math.ceil(inputs.length/256));pass.end()
     cmd.copyBufferToBuffer(output,0,staging,0,size+16)
     device.queue.submit([cmd.finish()])
     await staging.mapAsync(GPUMapMode.READ)
     const values=new Float32Array(staging.getMappedRange()).slice()
     staging.unmap()
     const error=await device.popErrorScope()
     if(error)throw Error(id+' '+error.message)
     if(values.slice(-4).some(x=>x!==-99))throw Error(id+' out of range')
     const diff=Math.max(...expected.map((v,i)=>Math.abs(v-values[i])))
     if(!Number.isFinite(diff))throw Error(id+' nonfinite output')
     if(code===good){
      checked++;worst=Math.max(worst,diff)
      // W3C WGSL f32 sin/cos permit 2^-11 each on [-pi, pi].
      // A rotated point can combine a trigonometric clock and two products.
      const trig=/\b(sin|cos)\(/.test(code)
      if(!trig)worstPlain=Math.max(worstPlain,diff)
      if(diff>(trig?4/2048+0.00001:0.00005))failures.push([id,diff])
     }else if(diff>0.05){detected++;minBroken=Math.min(minBroken,diff)}
     else failures.push([id,'miss'])
    }
   }
   for(const b of [input,output,staging])b.destroy()
   device.destroy()
   if(failures.length||faults.length)throw Error(JSON.stringify([failures.slice(0,4),faults.slice(0,4)]))
   return {checked,detected,worst,worstPlain,minBroken,adapter:adapter.info.vendor,architecture:adapter.info.architecture,samples:inputs.length/4}
  },cases)
  return {browser:browserType.name(),version:browser.version(),...metrics}
 }finally{await browser.close()}
}
;(async()=>{const result=[];for(const type of [chromium,webkit])result.push(await check(type));console.log(JSON.stringify(result))})().catch(e=>{console.error(e);process.exitCode=1})
