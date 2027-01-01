'use strict';
const assert=require('node:assert/strict');
const {zero_crossings:cross}=require(process.argv[2]);
let n=0;
const probes=[-32768,0,32767];
for(let length=0;length<=8;length++){
  for(let word=0;word<3**length;word++){
    const input=Int16Array.from({length},(_,i)=>probes[Math.floor(word/3**i)%3]);
    const copy=input.slice();
    const nonzero=Array.from(input,(v,i)=>[i,Math.sign(v)]).filter(([,s])=>s!==0);
    const expected=nonzero.slice(1).filter(([,s],i)=>s!==nonzero[i][1]).map(([i])=>i);
    const actual=cross(input);
    assert(actual instanceof Uint32Array);
    assert.deepEqual(Array.from(actual),expected);
    assert.deepEqual(input,copy);
    n++;
  }
}
console.log(JSON.stringify({zero_crossings:n}));
