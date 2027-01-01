"""Supplementary property checks. Does not change or replace any official decision."""
from score_round import Path,sys,json,grade,data,lines,digest,sha,require,verify,read,DEST
import re
JS={
 'pad':'''for(let n=0;n<=48;n++) {
   const a=Object.freeze(Array.from({length:n},(_,v)=>Object.freeze({v})))
   for(const i of [-1,0,.25,NaN,Infinity,n-1,n,n+1]) {
     const b=m.update(a,i,-77)
     if(b===a||b.length!==n||!a.every((v,j)=>j===i?b[j]!==v&&b[j].v===-77:b[j]===v))return false
   }}return true''',
 'caption':'''for(const s of ["", "aa", "🌊😄🚤", "A🌍β","éɢ"]) {
   const a=Array.from(s)
   for(let i=0;i<15;i++)if(m.trim(s,i)!==(a.length<=i?s:i?a.slice(0,i-1).join("")+"…":""))return false
 }return true''',
 'exposure':'''for(let i=-256;i<=256;i++)if(m.gain(i/2)!==2**(i/2))return false
 return [NaN,Infinity,-Infinity].every(x=>m.gain(x)===1)''',
 'clip':'''for(let a=-4;a<=4;a++)for(let b=a;b<=4;b++)
   for(let c=-4;c<=4;c++)for(let d=c;d<=4;d++)
   if(m.overlaps(a,b,c,d)!==(a<b&&c<d&&a<d&&b>c))return false
   return true''',
 'teardown':'''for(const recurse of [true,false])for(const fail of [true,false]){
  let n=0
  const f=m.once(()=>{n++;if(recurse&&n<3)f();if(fail)throw Error("test")})
  for(let j=0;j<8;j++)try{f()}catch{}
  if(n!==1)return false
 }return true''',
 'anchor':'''for(let n=0;n<4096;n++){
   const a=Object.freeze(Array.from({length:6},(_,i)=>n>>2*i&3))
   const b=m.last(a)
   if(JSON.stringify(b)!==JSON.stringify(a.filter((v,i)=>a.lastIndexOf(v)===i)))return false
 }return true''',
 'viewbox':'''const sizes=[.125,.5,1,4,17,100]
 for(let w of sizes)for(let h of sizes)for(let x of sizes)for(let y of sizes)
 if(Math.abs(m.fit(w,h,x,y)-Math.min(1,x/w,y/h))>1e-12||!Number.isFinite(m.fit(w,h,x,y)))return false
 return true''',
 'range':'''for(let a=-7;a<=7;a++)for(let b=-7;b<=7;b++)for(let t=-8;t<=8;t+=.5)
 if(m.inRange(a,b,t)!==(a<=t&&t<b))return false
 return true''',
 'units':'''return [0,90,-180,720,1e308,-1e308,Number.MAX_VALUE].every(d=>{
   const value=m.radians(d),want=d*(Math.PI/180)
   return Number.isFinite(value)&&Math.abs(value-want)<=Math.abs(want)*1e-15
 })''',
 'frames':'''for(let n=0;n<1024;n++)for(let c=1;c<=64;c++){
 const count=m.rows(n,c)
 if(!Number.isInteger(count)||count*c<n||(count-1)*c>=n)return false
 }return true'''
}
WASM={
'peaks':'''#[test]fn witness(){
  let x:Vec<_>=(i16::MIN..=i16::MAX).collect();
  assert!(peaks(&x,0).is_empty());
  for w in [1,2,7,32,65,256,257,511,65536,99999,usize::MAX]{
    let want:Vec<u16>=x.chunks(w).map(|row| row.iter().map(|&i|i.unsigned_abs()).max().unwrap()).collect();
    assert_eq!(peaks(&x,w),want);
  }
}''',
'premultiply':'''#[test]fn witness(){
  for a in 0..=255u8 {
    let mut x=Vec::new();let mut want=Vec::new();
    for b in 0..=255u8{
      let c=|t:u8|((u32::from(a)*u32::from(t)+127)/255)as u8;
      x.extend([b,255-b,b/2,a]);want.extend([c(b),c(255-b),c(b/2),a]);
    }
    x.extend([22,11,7]);assert_eq!(tint(&x),want);
  }
}'''}


def main(base):
    tasks={t['id']:t for t in verify(base)[0]}
    checks=data()[1]
    answers={a['id']:a for a in lines(base/'unseen/answers.jsonl')}
    entries={a['id']:a for a in lines(base/'unseen/grades.jsonl')}
    folder=base/'diagnostics'
    outcomes={}
    for k,test in (JS|WASM).items():
        a=answers[k]
        e=entries[k]
        require(e['submission']==digest(a) and sha(a['text'].encode())==a['response'],k)
        cfg=checks[k]|dict(test=test)
        # Intentionally check the controls independently, including clean-file assumptions.
        if k in WASM or tasks[k]['track']=='ts_repair':
            control=checks[k]['good']
        elif k=='frames':control=checks[k]['source'].replace('Math.floor','Math.ceil')
        elif k=='units':control=checks[k]['source']
        else:control=checks[k]['good']
        def probe(src):
            if k in WASM:return grade(tasks[k],src,cfg,folder)
            return grade(dict(track='ts_repair',id=k),src,dict(test=test),folder)
        def block(src):return '```'+('rust' if k in WASM else 'ts')+'\n'+src+'\n```'
        test_result=probe(block(control))
        doc=dict(submission=e['submission'],original=e['grade']['passed'],control=test_result)
        require(test_result['passed']==(k!='units'),k+' control '+test_result['reason'])
        if k=='units':
            require(test_result['reason']=='behavior','missing numeric counterexample')
            fix=control.replace('deg*Math.PI/180','deg*(Math.PI/180)')
            doc.update(repaired=probe(block(fix)),source=fix)
            require(doc['repaired']['passed'],k)
        if e['grade']['passed']:
            text=a['text']
            if tasks[k]['track'] in ('shipping','review'):
                obj=json.loads(re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$','',text))
                doc['bare_json']=text.strip().startswith('{')
                src=checks[k]['source']
                if tasks[k]['track']=='shipping':
                    doc['exact_keys']=set(obj)=={'replacement','verdict'}
                    if obj['verdict']=='FAIL':src=obj['replacement']
                else:
                    for p in obj['patches']:src=src.replace(p['search'],p['replace'])
                text=block(src)
            doc['extended']=probe(text)
        outcomes[k]=doc
        print(k,doc['control']['reason'],doc.get('extended',{}).get('reason','-'),flush=True)
    (folder/'boundaries.json').write_text(json.dumps(outcomes,indent=2)+'\n')


if __name__=='__main__':main(Path(sys.argv[1]))

