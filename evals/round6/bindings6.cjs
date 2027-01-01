'use strict';
const assert = require('node:assert/strict');
const { envelope } = require(process.argv[2]);
let seed = 451;
const next = () => (seed = (Math.imul(seed,1664525)+1013904223) >>> 0);
let count = 0;
function check(samples, size) {
  // Reference uses independent indexing and JavaScript numbers.
  const copy = samples.slice();
  const expected = [];
  if (size) for (const [i,v] of samples.entries()) {
    const bin = Math.floor(i / size);
    expected[bin] = Math.max(expected[bin] ?? 0, Math.abs(v));
  }
  const out = envelope(samples,size);
  assert(out instanceof Uint16Array);
  assert.deepEqual(Array.from(out),expected);
  assert.deepEqual(samples,copy);
  count++;
}
const sizes = [0,1,2,3,255,256,257,65535,2147483648,4294967295];
for (const n of [0,1,2,3,8,127,256,1025]) {
  const values = Int16Array.from({length:n},(_,i)=>[-32768,0,32767,-1][i%4]);
  for (const size of sizes) check(values,size);
}
for (let i=0;i<1024;i++) {
  const values = Int16Array.from({length:next()%1024},()=>next());
  check(values,i%2 ? next()%127 : next());
}
console.log(JSON.stringify({envelope:count}));
