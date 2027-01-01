"""After-action examples for the observed nonvisual defects. Never train on these."""
from score_round import Path,sys,require,verify,data,grade,lines,json,sha,digest,DEST
from boundaries import JS,WASM
from stage import block
from lessons import format_rs

NATIVE={
'permit':'''use std::sync::Arc;
use tokio::sync::{OwnedSemaphorePermit,Semaphore};
pub fn reserve(pool:Arc<Semaphore>,n:u32)->Option<OwnedSemaphorePermit>{
 if n==0{return None;}
 pool.try_acquire_many_owned(n).ok()
}
#[test]fn the_handle_owns_the_reservation(){
 let pool=Arc::new(Semaphore::new(8));
 assert!(reserve(pool.clone(),0).is_none());
 let permit=reserve(pool.clone(),6).unwrap();
 assert_eq!(pool.available_permits(),2);
 assert!(reserve(pool.clone(),3).is_none());
 drop(permit);
 assert_eq!(pool.available_permits(),8);
 pool.close();
 assert!(reserve(pool,1).is_none());
}
''',
'claim':'''use dashmap::DashMap;
pub fn pop(mail:&DashMap<u64,String>,id:u64)->Option<String>{
 mail.remove(&id).map(|(_,v)|v)
}
#[test]fn one_receiver_wins(){
 let mail=DashMap::new();mail.insert(0,"frame".into());mail.insert(9,"keep".into());
 std::thread::scope(|s|{
 let handles:Vec<_>=(0..16).map(|_|s.spawn(||pop(&mail,0))).collect();
 let found:Vec<_>=handles.into_iter().filter_map(|h|h.join().unwrap()).collect();
 assert_eq!(found,["frame"]);
 });
 assert_eq!(pop(&mail,9).as_deref(),Some("keep"));
}
''',
'scale':'''pub fn bytes(w:u32,h:u32,stride:u32)->Option<u32>{
 if w==0||h==0{return Some(0);}
 let last=w.checked_mul(4)?;
 if stride<last{return None;}
 (h-1).checked_mul(stride)?.checked_add(last)
}
#[test]fn compare_with_wide_arithmetic(){
 for w in [0,1,2,1<<30,u32::MAX]{
 for h in [0,1,2,100,u32::MAX]{
 for s in [0,3,4,100,u32::MAX-4,u32::MAX]{
 let row=u64::from(w)*4;
 let expected=if w==0||h==0{Some(0)}else if u64::from(s)<row{None}else{
 u32::try_from(u128::from(s)*u128::from(h-1)+u128::from(row)).ok()
 };
 assert_eq!(bytes(w,h,s),expected);
 }}}
}
''',
'channel':'''use tokio::sync::mpsc::Receiver;
pub async fn first(rx:&mut Receiver<Vec<u8>>)->Option<Vec<u8>>{
 while let Some(payload)=rx.recv().await{
 if !payload.is_empty(){return Some(payload)}
 }
 None
}
#[tokio::test]async fn cancellation_then_drain(){
 let(t,mut r)=tokio::sync::mpsc::channel(4);
 t.send(vec![]).await.unwrap();
 tokio::select!{biased;_=first(&mut r)=>panic!("heartbeat"),_=std::future::ready(())=>{}}
 for byte in [3,8]{t.send(vec![byte]).await.unwrap()}
 drop(t);
 assert_eq!(first(&mut r).await,Some(vec![3]));
 assert_eq!(r.try_recv().unwrap(),vec![8]);
 assert_eq!(first(&mut r).await,None);
}
''',
'index':'''use dashmap::DashMap;
pub fn hit(m:&DashMap<u64,u16>,key:u64)->u16{
 let mut slot=m.entry(key).or_default();
 let before=*slot;
 *slot=before.saturating_add(1);
 before
}
#[test]fn racing_counts_saturate(){
 let m=DashMap::new();m.insert(5,u16::MAX-9);
 std::thread::scope(|scope|{
 for _ in 0..8{scope.spawn(||{for _ in 0..50{hit(&m,5);hit(&m,6);}});}
 });
 assert_eq!(hit(&m,5),u16::MAX);
 assert_eq!(hit(&m,6),400);
}
''',
'lease':'''use std::sync::Arc;
pub fn serve(data:Arc<[u8]>)->(Arc<[u8]>,impl Fn()->Arc<[u8]>){
 (Arc::clone(&data),move||Arc::clone(&data))
}
#[test]fn ownership_outlives_factory(){
 let(source,read)=serve(Arc::from([0,1]));
 let a=read();let b=read();
 drop(read);
 assert!(Arc::ptr_eq(&a,&b)&&Arc::ptr_eq(&a,&source));
 drop(source);
 assert_eq!(&*a,&[0,1]);
}
''',
'crop':'''pub fn crop(name:&str,limit:usize)->&str{
 &name[..name.floor_char_boundary(limit)]
}
#[test]fn scalar_boundaries(){
 let text="a🪸星";
 for n in 0..=text.len()+1{
 let part=crop(text,n);
 assert!(part.len()<=n);
 assert_eq!(part.as_ptr(),text.as_ptr());
 assert!(text[part.len()..].chars().next().is_none_or(|ch|part.len()+ch.len_utf8()>n));
 }
 assert_eq!(crop(text,usize::MAX),text);
}
''',
'swap':'''pub fn swap(slot:&mut Vec<u8>,frame:Vec<u8>)->Vec<u8>{
 std::mem::replace(slot,frame)
}
#[test]fn moves_both_allocations(){
 let mut slot=vec![1,2,3];let frame=vec![7;8192];
 let (old,new)=(slot.as_ptr(),frame.as_ptr());
 let previous=swap(&mut slot,frame);
 assert_eq!(previous.as_ptr(),old);assert_eq!(slot.as_ptr(),new);
 assert_eq!(slot.len(),8192);
}
''',
'premultiply':'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn tint(rgba:&[u8])->Vec<u8>{
 let mut result=Vec::with_capacity(rgba.len()/4*4);
 for pixel in rgba.chunks_exact(4){
 let a=u16::from(pixel[3]);
 for &v in &pixel[..3]{result.push(((u16::from(v)*a+127)/255) as u8)}
 result.push(pixel[3]);
 }
 result
}
#[test]fn halfway_rounding_and_tail(){
 assert_eq!(tint(&[1,2,255,128,255]),[1,1,128,128]);
 assert_eq!(tint(&[255,255,255,0]),[0;4]);
}
'''
}
SERVICE={
 'caption':'''export function trim(s:string,n:number):string {
  if (n <= 0) return ""
  const points = Array.from(s)
  if (points.length <= n) return s
  return points.slice(0, n - 1).join("") + "…"
}''',
 'viewbox':dict(verdict='FAIL',replacement='export const fit = (w:number,h:number,x:number,y:number) => Math.min(1,x/w,y/h)'),
 'range':dict(verdict='PASS',replacement=None),
 'anchor':dict(verdict='PASS',replacement=None)
}


def build(base):
    verify(base)
    tasks,hidden=data()
    tasks={t['id']:t for t in tasks}
    index={r['id']:r for r in lines(base/'unseen/grades.jsonl')}
    dest=DEST/'regressions'
    dest.mkdir(exist_ok=True)
    proofs={}
    for k,source in (NATIVE|SERVICE).items():
        require(index[k]['grade']['passed'] is False,k)
        task=tasks[k]
        if k in NATIVE:src,suffix=format_rs(source),'rs'
        elif k=='caption':src,suffix=source+'\n','ts'
        else:src,suffix=json.dumps(source,indent=2)+'\n','json'
        response=src if suffix=='json' else block('rust' if suffix=='rs' else 'ts',src)
        tests=[hidden[k]]
        if k in JS or k in WASM:tests.append(hidden[k]|dict(test=(JS|WASM)[k]))
        verdicts=[grade(task,response,o,base/'diagnostics') for o in tests]
        print(k,[v['reason'] for v in verdicts],flush=True)
        if not all(v['passed'] for v in verdicts):
            print(str(verdicts)[:740]);raise ValueError(k)
        (dest/(k+'.'+suffix)).write_text(src)
        proofs[k]=dict(submission=index[k]['submission'],source=sha(src.encode()),results=verdicts)
    (base/'diagnostics/regression.json').write_text(json.dumps(proofs,indent=2)+'\n')


if __name__=='__main__':build(Path(sys.argv[1]))

