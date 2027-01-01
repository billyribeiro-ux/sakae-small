"""Authoring only. None of the expected results enter an inference prompt."""
from pathlib import Path
import json
DIR=Path(__file__).resolve().parent
tasks=[]
refs={}
def task(key,track,prompt,**ref):
    tasks.append(dict(id=key,track=track,prompt=prompt))
    refs[key]=ref

def rust(key,track,description,correct,wrong,check):
    source='\n```rust\n'+wrong+'\n```' if track=='rust_repair' else ''
    env='wasm-bindgen' if track=='wasm32' else 'Tokio (full), Axum and DashMap'
    task(key,track,description+source+'\nDeliver one complete Rust 2024 lib.rs in a rust code block. Dependencies include '+env+'. It must build and test without warnings or unsafe code.',
        good=correct,bad=wrong,test=check)

def specimen(key,txt,good,old,new,test,group='rust_build'):
    assert good.count(old)==1
    rust(key,group,txt,good,good.replace(old,new),test)

specimen('parcel','Build a bounded notification port. pub fn notify(out:&tokio::sync::mpsc::Sender<String>,body:String) -> Result<(),(u16,String)> must never wait. Deliver once, or give the exact message back with 429 for a full queue and 410 for a disconnected listener.',
'''use tokio::sync::mpsc::{Sender,error::TrySendError};
pub fn notify(out:&Sender<String>,body:String)->Result<(),(u16,String)> {
 out.try_send(body).map_err(|e|match e {TrySendError::Full(v)=>(429,v), TrySendError::Closed(v)=>(410,v)})
}''','429','410',
'''#[test] fn witness(){let(t,mut r)=tokio::sync::mpsc::channel(1);assert_eq!(notify(&t,"雨".into()),Ok(()));assert_eq!(notify(&t,"b".into()),Err((429,"b".into())));assert_eq!(r.try_recv().unwrap(),"雨");drop(r);assert_eq!(notify(&t,"z".into()),Err((410,"z".into())));}''')
specimen('lenses','Implement pub fn mark(map:&dashmap::DashMap<String,u32>,camera:String,frame:u32) -> bool. Store the largest observed frame per camera. Return true on first sight including zero or when increasing the record. Concurrent submission must have exactly one winner for any fresh equal frame.',
'''use dashmap::{DashMap,mapref::entry::Entry};
pub fn mark(map:&DashMap<String,u32>,camera:String,frame:u32)->bool {
 match map.entry(camera){Entry::Vacant(v)=>{v.insert(frame);true},Entry::Occupied(mut e) if *e.get()<frame=>{e.insert(frame);true},_=>false}
}''','<frame','<=frame',
'''#[test] fn witness(){let m=dashmap::DashMap::new();assert!(mark(&m,"a".into(),0));assert!(!mark(&m,"a".into(),0));std::thread::scope(|s|{let jobs=(0..10).map(|_|s.spawn(||mark(&m,"b".into(),8))).collect::<Vec<_>>();assert_eq!(jobs.into_iter().map(|j|j.join().unwrap() as usize).sum::<usize>(),1);});assert!(!mark(&m,"b".into(),7));assert_eq!(*m.get("b").unwrap(),8);}''')
specimen('rack','A renderer collects byte frames for export. Define pub fn drain(rack:&std::sync::Mutex<Vec<Vec<u8>>>) -> Option<Vec<Vec<u8>>>. Return the queued frames in order, clearing the queue. Immediately return None on contention or poison. An available empty rack is a successful read.',
'''pub fn drain(rack:&std::sync::Mutex<Vec<Vec<u8>>>)->Option<Vec<Vec<u8>>>{
 let mut locked=rack.try_lock().ok()?;Some(std::mem::take(&mut *locked))
}''','std::mem::take(&mut *locked)','{locked.reverse();std::mem::take(&mut *locked)}',
'''#[test]fn witness(){let r=std::sync::Mutex::new(vec![vec![4],vec![3,8]]);let g=r.lock().unwrap();assert_eq!(drain(&r),None);drop(g);assert_eq!(drain(&r),Some(vec![vec![4],vec![3,8]]));assert_eq!(drain(&r),Some(vec![]));let _=std::panic::catch_unwind(||{let _guard=r.lock().unwrap();panic!("poison")});assert_eq!(drain(&r),None);}''')
specimen('output','For an encoder provide pub type Encode = fn(String) -> std::pin::Pin<Box<dyn std::future::Future<Output=Result<Vec<u8>,usize>> + Send>> and pub fn encoder(limit:usize) -> impl Fn(String) -> std::pin::Pin<Box<dyn std::future::Future<Output=Result<Vec<u8>,usize>> + Send>>. Return exact UTF-8 bytes up to the inclusive byte limit. On excess return the number of extra bytes. Empty is valid.',
'''use std::{future::Future,pin::Pin};
type Pending=Pin<Box<dyn Future<Output=Result<Vec<u8>,usize>>+Send>>;
pub type Encode=fn(String)->Pending;
pub fn encoder(limit:usize)->impl Fn(String)->Pending{move|s|Box::pin(async move{if s.len()>limit{Err(s.len()-limit)}else{Ok(s.into_bytes())}})}''','s.len()>','s.chars().count()>',
'''#[tokio::test]async fn witness(){let f=encoder(3);assert_eq!(f("雪".into()).await,Ok(vec![233,155,170]));assert_eq!(f("雪🚀".into()).await,Err(4));assert_eq!(f(String::new()).await,Ok(vec![]));assert_eq!(encoder(0)("a".into()).await,Err(1));}''')
specimen('lift','Fix this staging service without changing its interface. Only one caller may run during a pending move. Report occupied or closed as Err(1) without polling the work. Forward all other results. Dropping a pending move frees the lane.',
'''pub async fn launch<F:std::future::Future<Output=Result<u64,u8>>>(lane:&tokio::sync::Semaphore,work:F)->Result<u64,u8>{
 let _slot=lane.try_acquire().map_err(|_|1u8)?;
 work.await
}''','let _slot=lane.try_acquire().map_err(|_|1u8)?;', 'if lane.try_acquire().is_err(){return Err(1)}',
'''#[tokio::test]async fn witness(){let lane=tokio::sync::Semaphore::new(1);{let work=launch(&lane,std::future::pending());tokio::pin!(work);tokio::select!{biased;_= &mut work=>panic!(),_=std::future::ready(())=>{}};assert_eq!(lane.available_permits(),0);assert_eq!(launch(&lane,async{panic!()}).await,Err(1));}assert_eq!(lane.available_permits(),1);assert_eq!(launch(&lane,async{Err(9)}).await,Err(9));lane.close();assert_eq!(launch(&lane,async{Ok(4)}).await,Err(1));}''','rust_repair')
specimen('sprites','The atlas installer fails to compile. Repair it. Keep its public API. Both returned observers must see mutations of the same live coordinate and must be able to outlive the installer.',
'''use std::sync::{Arc,atomic::{AtomicU32,Ordering}};
pub fn track(v:Arc<AtomicU32>)->(impl Fn(u32),impl Fn()->u32){
 let read=Arc::clone(&v);
 (move |n|v.store(n,Ordering::Release),move ||read.load(Ordering::Acquire))
}''','let read=Arc::clone(&v);','let read=v;',
'''#[test]fn witness(){let r=std::sync::Arc::new(std::sync::atomic::AtomicU32::new(30));let(w,get)=track(r.clone());assert_eq!(get(),30);w(71);assert_eq!(r.load(std::sync::atomic::Ordering::SeqCst),71);drop(r);assert_eq!(get(),71);}''','rust_repair')
specimen('codec','Fix a malformed decoder. Preserve the API, reject incomplete RGB triples with the count of trailing bytes, and return the number of complete pixels for valid buffers.',
'''pub async fn pixels(raw:Vec<u8>)->Result<usize,usize>{
 if raw.len()%3!=0{return Err(raw.len()%3)}
 Ok(raw.len()/3)
}''','Ok(raw.len()/3)','Ok(raw.len()/3);',
'''#[tokio::test]async fn witness(){for i in 0..101{assert_eq!(pixels(vec![0;i]).await,if i%3==0{Ok(i/3)}else{Err(i%3)})}}''','rust_repair')
specimen('palette','This color cache fails on a first insertion. Fix it without changing the API. Each palette stores its distinct swatch IDs in insertion order and returns the size after the call. Concurrent updates must be atomic.',
'''pub fn remember(colors:&dashmap::DashMap<String,Vec<u32>>,name:String,id:u32)->usize{
 let mut list=colors.entry(name).or_default();if !list.contains(&id){list.push(id)}list.len()
}''','colors.entry(name).or_default()','colors.get_mut(&name).unwrap()',
'''#[test]fn witness(){let c=dashmap::DashMap::new();for(i,n)in [(7,1),(6,2),(7,2)]{assert_eq!(remember(&c,"s".into(),i),n)}assert_eq!(*c.get("s").unwrap(),vec![7,6]);std::thread::scope(|s|{for _ in 0..10{s.spawn(||{remember(&c,"p".into(),9);});}});assert_eq!(*c.get("p").unwrap(),vec![9]);}''','rust_repair')
specimen('mirror','For our browser editor expose pub fn flip(data:&[u8],width:usize)->Vec<u8> through wasm-bindgen. Mirror each full row of grayscale pixels independently, preserving a trailing partial row byte for byte. Width zero returns an empty array.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]pub fn flip(data:&[u8],width:usize)->Vec<u8>{if width==0{return vec![]}let mut out=data.to_vec();for c in out.chunks_exact_mut(width){c.reverse()}out}''','chunks_exact_mut','chunks_mut',
'''#[test]fn witness(){for w in 0..12{for n in 0..19{let d:Vec<u8>=(0..n).collect();let mut f=d.clone();if w==0{f.clear()}else{for j in 0..f.len()/w{f[j*w..j*w+w].reverse();}}assert_eq!(flip(&d,w),f);}}}''','wasm32')
specimen('slope','Expose pub fn rises(heights:&[i16])->Vec<i32> via wasm-bindgen. Return each signed adjacent difference (next minus previous). Omit pairs containing the missing height i16::MIN, never bridge a gap, and preserve the full arithmetic range.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]pub fn rises(heights:&[i16])->Vec<i32>{heights.windows(2).filter(|p|!p.contains(&i16::MIN)).map(|p|p[1]as i32-p[0]as i32).collect()}''','!p.contains(&i16::MIN)','p[0]!=i16::MIN',
'''#[test]fn witness(){assert_eq!(rises(&[-32767,32767,i16::MIN,0,0,4,-7]),vec![65534,0,4,-11]);assert!(rises(&[]).is_empty()&&rises(&[7]).is_empty());}''','wasm32')

def ts(key,brief,good,wrong,test,verdict=None):
    source=good if verdict=='PASS' else wrong
    style='Give a release verdict in JSON with fields verdict (PASS or FAIL) and replacement (null when passing, otherwise a string with the entire corrected TypeScript module). Preserve the public API.' if verdict else 'Return only the full repaired module in one TypeScript code block. Keep the public API.'
    task(key,'shipping' if verdict else 'ts_repair',brief+'\n```ts\n'+source+'\n```\n'+style,
         good=good,bad=wrong,source=source,test=test,expected=verdict)

ts('interval','The slider skips a full sample on exact boundaries. Return the number of positive tick positions up to and including elapsed for a positive step. Negative elapsed returns zero.',
 'export function ticks(elapsed:number,step:number){return Math.max(0,Math.floor(elapsed/step))}',
 'export function ticks(elapsed:number,step:number){return Math.ceil(elapsed/step)-1}',
 'return [-7,0,1,5,6,10].every((n,i)=>m.ticks(n,5)===[0,0,0,1,1,2][i])')
ts('immutable','Editing one point currently changes the original artwork. Return a fresh array, translate the selected point, leave the rest referentially identical, and allow a missing index.',
 'export const move=(v:number[][],idx:number,dx:number)=>v.map((p,i)=>i===idx?[p[0]+dx,p[1]]:p)',
 'export const move=(v:number[][],idx:number,dx:number)=>{v[idx][0]+=dx;return v}',
 'const a=[[0,1],[5,6]],b=m.move(a,1,3);return b!==a&&b[0]===a[0]&&b[1][0]===8&&b[1][1]===6&&a[1][0]===5&&m.move(a,5,2)[1]===a[1]')
ts('snap','Inspect our layout helper. A percentage must be clamped into [0,100]. Every nonfinite input must return 0.',
 'export function cap(x:number){return Number.isFinite(x)?Math.max(0,Math.min(100,x)):0}',
 'export function cap(x:number){return Math.max(0,Math.min(100,x))}',
 'return [-1,0,3.1,80,101,Infinity,NaN].every((x,i)=>m.cap(x)===[0,0,3.1,80,100,0,0][i])','FAIL')
ts('asset','Before release check our sprite ID parser. Return everything before the final dot only when the dot is neither first nor last. Otherwise keep the whole name.',
 'export const stem=(s:string)=>{const i=s.lastIndexOf(".");return i>0&&i<s.length-1?s.slice(0,i):s}',
 'export const stem=(s:string)=>s.split(".")[0]',
 'return ["a.b.png",".foo","arch.","plain"].every((s,i)=>m.stem(s)===["a.b",".foo","arch.","plain"][i])','PASS')
ts('loop','Evaluate this animation helper. A frame offset can be any signed integer. For a positive integer clip length, wrap into 0 through length minus one.',
 'export function frame(n:number,length:number){return ((n%length)+length)%length}',
 'export function frame(n:number,length:number){return n%length}',
 'return Array.from({length:60},(_,i)=>i-30).every(v=>m.frame(v,7)===(v+35)%7)','FAIL')
ts('retention','Can this cache trim ship? Retain the most recent n items in chronological order in a fresh array. n is a nonnegative integer. Do not mutate caller input.',
 'export const keep=(items:string[],n:number)=>items.slice(Math.max(0,items.length-n))',
 'export const keep=(items:string[],n:number)=>items.slice(-n)',
 'const a=["b","d","a"];return m.keep(a,0).length===0&&m.keep(a,5)!==a&&m.keep(a,2).join("")==="da"&&a.length===3','PASS')
ts('layers','Review a layer visibility toggle. Change the value of exactly the requested key if present. Keep other keys and never write to the caller map.',
 'export function toggle(m:Map<string,boolean>,k:string){const n=new Map(m);if(n.has(k))n.set(k,!n.get(k));return n}',
 'export function toggle(m:Map<string,boolean>,k:string){const n=new Map(m);if(n.get(k))n.set(k,false);return n}',
 'const a=new Map([["x",false],["y",true]]);return m.toggle(a,"x").get("x")===true&&!a.get("x")&&!m.toggle(a,"y").get("y")&&!m.toggle(a,"z").has("z")','FAIL')
ts('chunk','Review this upload size function. Count the required requests for a nonnegative safe integer byte length and a positive safe integer maximum chunk size. Empty uploads require zero calls.',
 'export function pages(size:number,chunk:number){return Math.ceil(size/chunk)}',
 'export function pages(size:number,chunk:number){return Math.floor(size/chunk)+1}',
 'return [0,1,3,4,6].every((s,i)=>m.pages(s,3)===[0,1,1,2,2][i])','PASS')

from run_20k_qwen_stress_replay import TOOLS
task('source','agent','Open /workspace/map/src/lib/Zoom.svelte for inspection. No edits or other actions.',tool='read_file',args={'file_path':'/workspace/map/src/lib/Zoom.svelte'})
task('retry','agent','Change only the unique button label Retry batch to Retry export in /workspace/workbench/src/lib/Status.svelte using a single edit.',tool='edit',args=dict(file_path='/workspace/workbench/src/lib/Status.svelte',old_string='Retry batch',new_string='Retry export'))
for t in tasks[-2:]:t['tools']=TOOLS


def scene(key,track,story,title,action,status,kind=''):
    fmt='one standalone Svelte 5 component in a svelte block' if track=='svelte' else 'one standalone page in an html block. The environment supplies the ES module three and the global gsap'
    criteria=dict(title=title,button=action,output=status,kind=kind)
    p=f'{story} The h1 should be “{title}”. A native button named “{action}” must expose the text “{status}” only after activation. Support keyboard use, phone and desktop layouts (360 and 1280 px) and reduced motion without horizontal overflow. No external requests. Deliver only {fmt}.'
    task(key,track,p,**criteria)

def solid(key,story,name,action,status):
    scene(key,'3d',story+' Build the object with lit perspective geometry in Three.js WebGL. A 600 ms mechanical movement should reverse from the current pose on repeated clicks. The object stays still between moves and visible without scrolling.',name,action,status)

solid('prism','Create an interactive optics manual. Fan out five tinted glass prisms from a stacked set into a spectrum. Use jewel tones against warm paper.','Optical Table','Disperse','Spectrum ready')
solid('dock','Design a dark industrial visualization of a space station. Extend four solar arrays from the central cylindrical body.','Aurora Dock','Deploy','Arrays deployed')
solid('record','Present a listening room with a physical turntable. Lift the tonearm, move it over the record and lower it. Respect the pivot at its base.','Side A','Cue needle','Needle cued')
scene('skiff','motion','Create a coastal travel poster in two inks. A visible SVG boat crosses a channel along a curved wake in 650ms. The same button reverses the crossing, including mid-animation. Keep the graphic in view.','Channel Post','Cross','Moored')
scene('petals','motion','Design an art nouveau botanical stamp. Make an SVG bloom sprout from its central bud using GSAP in 650ms. Keep the artwork in the first viewport. Rapid clicks must reverse from the current progress.','March Bloom','Bloom','Flower open','gsap')
scene('timeline','motion','Build a scroll-driven graphic score of a monsoon using a pinned SVG. Spread the reading across at least three viewports. Scroll position controls the inked rainfall bars in both directions. The button reveals the units separately from scrolling.','Rain Ledger','Show units','Millimetres','scroll')
for k,story,title,action,label in [
 ('deck','Design a high-contrast architecture fair catalogue with a speaker biography and timing.','Open City','Speakers','Speaker list'),
 ('trip','Build a dense transit dashboard showing a transfer, its cost and its platform number.','Night Ferry','Connection','Transfer details'),
 ('archive','A Swiss record archive needs a typographic listening list. Include a sequence of three tracks and durations.','Stereo Index','Tracklist','Playing order')]:
    scene(k,'layout',story+' Put the detail in a named modal. It must capture focus, close on Escape, return focus to its opener and reopen.',title,action,label)
scene('meter','svelte','Make a museum volume stepper. Show the exact value in an output such as “Level 2”. From level 2, Up increases and Down decreases by one, clamped to 1 through 5.','Sound Desk','Up','Level 3')
scene('locker','svelte','Build a locker control that starts Available. Claim switches to Release and announces the new state through a live region. Releasing restores availability and the original control.','North Hall','Claim','Claimed')
scene('journey','svelte','Design a route mileage selector with three native buttons named Metro, Tram and Bus. Show the chosen mode and distance as exact text in an output. Metro is 12, Tram is 6 and Bus is 19. Default to Metro. Expose selection through aria-pressed.','Lines','Bus','Bus 19')

if __name__=='__main__':
    assert len(tasks)==len(refs)==32
    (DIR/'briefs.jsonl').write_text(''.join(json.dumps(t,ensure_ascii=False)+'\n' for t in tasks))
    (DIR/'private.json').write_text(json.dumps(refs,indent=2)+'\n')

