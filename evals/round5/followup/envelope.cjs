'use strict';
const assert=require('node:assert/strict');
const {envelope}=require(process.argv[2]);
const samples=Int16Array.from({length:65536},(_,i)=>i-32768);
const original=samples.slice();
const sizes=[0,1,2,3,5,31,64,1000,32767,65536,65537,4294967295];
let outputs=0;
for(const size of sizes){
  const actual=envelope(samples,size);
  assert(actual instanceof Uint16Array);
  assert.equal(actual.length,size?Math.ceil(samples.length/size):0);
  for(let j=0;j<actual.length;j++){
    let largest=0;
    for(let i=j*size;i<Math.min(samples.length,(j+1)*size);i++)
      largest=Math.max(largest,Math.abs(samples[i]));
    assert.equal(actual[j],largest);
  }
  assert.deepEqual(samples,original);
  outputs+=actual.length;
}
assert.equal(envelope(new Int16Array(),2).length,0);
console.log(JSON.stringify({samples:samples.length,sizes,outputs}));
