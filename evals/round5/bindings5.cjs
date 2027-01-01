'use strict';
const assert = require('node:assert/strict');
const w = require(process.argv[2]);
let seed = 1739;
const next = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0);
const counts = {};
function test(name, Type, input, expected, ...extra) {
  const preserved = input.slice();
  const got = w[name](input, ...extra);
  assert(got instanceof Type);
  assert.deepEqual(Array.from(got), expected, name);
  assert.deepEqual(input, preserved);
  counts[name] = (counts[name] || 0) + 1;
}
for (let i = 0; i <= 256; i++) {
  const a = i === 3 ? Int16Array.of(-32768,32767,-32768) :
    Int16Array.from({length:i}, () => next() >> 16);
  const means = [], xs = [], ys = [];
  for (let j=1; j<a.length; j+=2) {
    xs.push(a[j-1]); ys.push(a[j]);
    means.push(Math.trunc((a[j-1]+a[j])/2) || 0);
  }
  test('mono', Int16Array, a, means);
  test('deltas', Int32Array, a, Array.from(a.slice(1), (x,j) => x-a[j]));
  test('extent', Int16Array, a, xs.length ?
    [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)] : []);
  const samples = Float32Array.from([...a].map(x=>x/17000).concat(
    [NaN,Infinity,-Infinity,-0,-1,1,0,1e-38,-1e-38]));
  test('pcm8', Uint8Array, samples, Array.from(samples,x => {
    if (Number.isNaN(x)) return 128;
    if (x<0 && x>-1/128) return 127;
    return Math.max(0,Math.min(255,Math.floor(128+x*127.5)));
  }));
  const width=i%13, height=(next()>>>16)%12;
  const data=Uint8Array.from({length:width*height*4+(i%4===1?1:0)},()=>next()>>>24);
  const points=[];
  for(let j=3;j<data.length;j+=4) {
    if((next()>>>29)!==0 || i%7===1) data[j]=0;
    if(data[j])points.push([Math.floor(j/4)%width,Math.floor(j/(4*width))]);
  }
  const col=points.map(p=>p[0]), row=points.map(p=>p[1]);
  test('ink_box',Uint32Array,data,points.length && width && data.length%(4*width)===0 ?
    [Math.min(...col),Math.min(...row),Math.max(...col)+1,Math.max(...row)+1] : [],width);
}
test('ink_box', Uint32Array, Uint8Array.of(1,1,1,255), [], 0xffffffff);
console.log(JSON.stringify(counts));
