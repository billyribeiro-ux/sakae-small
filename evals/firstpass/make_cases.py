"""Authoring only. Public briefs and private checks live in separate files."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
tasks=[]
checks={}


def add(name,track,prompt,**oracle):
    tasks.append(dict(id=name,track=track,prompt=prompt))
    checks[name]=oracle


def rs(name,prompt,probe,good,bad=None,wasm=False):
    track='wasm32' if wasm else 'rust_repair' if bad else 'rust_build'
    package='wasm-bindgen 0.2' if wasm else 'Tokio 1.55 full, DashMap 6.2 and Axum 0.8'
    if bad:
        prompt+='\nBroken src/lib.rs\n```rust\n'+bad+'\n```'
    add(name,track,prompt+f'\nEnvironment: Rust 2024, {package}. Return a single complete src/lib.rs in one rust code block. It must pass cargo test without warnings or unsafe code.',
        test=probe,good=good,bad=bad)

rs('kiln','A ceramics shop shares a firing chamber across orders. Implement pub async fn glaze(gate: std::sync::Arc<tokio::sync::Semaphore>, run: impl std::future::Future<Output=bool>) -> u16. Reject occupied or closed chambers immediately with 409 without running the job. Keep one place occupied until the job settles or is cancelled. Return 201 on success and 422 on failure.',
'''#[tokio::test] async fn witness() {
    let g=std::sync::Arc::new(tokio::sync::Semaphore::new(1));
    let f=glaze(g.clone(),async {tokio::task::yield_now().await;assert_eq!(g.available_permits(),0);false});
    assert_eq!(f.await,422);assert_eq!(g.available_permits(),1);
    let job=tokio::spawn(glaze(g.clone(),std::future::pending()));
    tokio::time::timeout(std::time::Duration::from_secs(1),async {while g.available_permits()>0 {tokio::task::yield_now().await;}}).await.unwrap();
    assert_eq!(glaze(g.clone(),async{panic!()}).await,409);
    job.abort();let _=job.await;
    assert_eq!(glaze(g.clone(),async{true}).await,201);
    g.close();assert_eq!(glaze(g,async{panic!()}).await,409);
}''',
'''pub async fn glaze(gate: std::sync::Arc<tokio::sync::Semaphore>,run:impl std::future::Future<Output=bool>)->u16{
let Ok(_hold)=gate.try_acquire_owned() else{return 409};if run.await{201}else{422}}''')
rs('spools','A print shop records thread used per spool. Implement pub fn spend(ledger: &dashmap::DashMap<String,u64>, spool:String, metres:u64)->(String,u64). Return the original identifier and new total. Missing totals start at zero. Concurrent additions must never get lost. Clamp at the u64 maximum.',
'''#[test] fn witness(){let l=dashmap::DashMap::new(); std::thread::scope(|s|{for _ in 0..6{s.spawn(||{for _ in 0..500{let _=spend(&l,"桂".into(),1);}});}});
assert_eq!(spend(&l,"桂".into(),0),("桂".into(),3000));assert_eq!(spend(&l,"桂".into(),u64::MAX).1,u64::MAX);assert_eq!(spend(&l,"y".into(),0).1,0);assert_eq!(l.len(),2);}''',
'''pub fn spend(ledger:&dashmap::DashMap<String,u64>,spool:String,metres:u64)->(String,u64){
let mut guard=ledger.entry(spool.clone()).or_default(); *guard=guard.saturating_add(metres); (spool,*guard)}''')
rs('ferry','Provide a Rust ferry ticket desk. pub fn desk(capacity:usize) -> (std::sync::Arc<tokio::sync::Semaphore>, impl Fn() -> Option<tokio::sync::OwnedSemaphorePermit>). The returned closure immediately issues a ticket or None. The desk owner must see live capacity and may close the desk. Tickets restore capacity on drop.',
'''#[test] fn witness(){let (desk,take)=super::desk(2);let a=take().unwrap();let b=take().unwrap();assert_eq!(desk.available_permits(),0);assert!(take().is_none());drop(a);assert_eq!(desk.available_permits(),1);let c=take().unwrap();drop((b,c));desk.close();assert!(take().is_none());}''',
'''use std::sync::Arc;use tokio::sync::{OwnedSemaphorePermit,Semaphore};
pub fn desk(capacity:usize)->(Arc<Semaphore>,impl Fn()->Option<OwnedSemaphorePermit>){let gate=Arc::new(Semaphore::new(capacity));(gate.clone(),move||gate.clone().try_acquire_owned().ok())}''')
rs('glass','A display wall calls a storage plug-in. Declare public type Persist = fn(Vec<u8>) -> std::pin::Pin<Box<dyn std::future::Future<Output=Result<usize,u8>> + Send>>. Implement pub fn recorder() -> Persist. Its returned function asynchronously reports the byte count for nonempty buffers of up to 75 bytes, error 2 for empty, error 3 for larger buffers.',
'''#[tokio::test] async fn witness(){let cb:Persist=recorder();for (n,res) in [(0,Err(2)),(1,Ok(1)),(75,Ok(75)),(76,Err(3))]{assert_eq!(cb(vec![3;n]).await,res);}}''',
'''pub type Persist=fn(Vec<u8>)->std::pin::Pin<Box<dyn std::future::Future<Output=Result<usize,u8>>+Send>>;
pub fn recorder()->Persist{|b|Box::pin(async move{match b.len(){0=>Err(2),1..=75=>Ok(b.len()),_=>Err(3)}})}''')

def repair(key,brief,broken,before,after,probe):
    assert broken.count(before)==1
    rs(key,brief+' Repair the module without changing its public API.',probe,broken.replace(before,after),broken)

repair('platen','Two press heads can run at once despite capacity one. A busy head must return None immediately and a successful head returns the reading. Cancellation must return the slot.',
'''use std::sync::Arc;
use tokio::sync::Semaphore;
pub async fn inspect<F:std::future::Future<Output=u32>>(pool:Arc<Semaphore>,sensor:F)->Option<u32>{
    match pool.try_acquire_owned(){Ok(_)=>{},Err(_)=>return None}
    Some(sensor.await)
}''','match pool.try_acquire_owned(){Ok(_)=>{},Err(_)=>return None}','let _ticket=pool.try_acquire_owned().ok()?;',
'''#[tokio::test] async fn witness(){let p=std::sync::Arc::new(tokio::sync::Semaphore::new(1));assert_eq!(inspect(p.clone(),async {assert_eq!(p.available_permits(),0);tokio::task::yield_now().await;17}).await,Some(17));let task=tokio::spawn(inspect(p.clone(),std::future::pending()));tokio::time::timeout(std::time::Duration::from_secs(1),async{while p.available_permits()>0{tokio::task::yield_now().await;}}).await.unwrap();assert_eq!(inspect(p.clone(),async{panic!()}).await,None);task.abort();let _=task.await;assert_eq!(p.available_permits(),1);}''')
repair('relay','The repair kiosk fails to build. Give the installer a reference-counted handle to the same queue and return its strong count after installation.',
'''use std::sync::Arc;
pub fn attach(queue:Arc<Vec<String>>,install:impl FnOnce(Arc<Vec<String>>))->usize{
    install(queue);
    Arc::strong_count(&queue)
}''','install(queue)','install(queue.clone())',
'''#[test] fn witness(){let q=std::sync::Arc::new(vec!["a".into()]);let mut h=None;let n=attach(q.clone(),|x|h=Some(x));assert_eq!(n,3);assert!(std::sync::Arc::ptr_eq(&q,&h.unwrap()));}''')
repair('rings','A kiln monitor fails to compile. Its sensor callback must asynchronously return the doubled reading for values 0 through 31 and Err(9) above that.',
'''pub type Sensor=fn(u8)->std::pin::Pin<Box<dyn std::future::Future<Output=Result<u8,u8>>+Send>>;
pub fn monitor()->Sensor{
    |n| Box::pin(async move{ if n>31{return Err(9)} Ok(n*2); })
}''','Ok(n*2);','Ok(n*2)',
'''#[tokio::test] async fn witness(){let f:Sensor=monitor();for i in 0..=255{assert_eq!(f(i).await,if i>31{Err(9)}else{Ok(i*2)});}}''')
repair('editions','An edition counter should return the incremented per-label value starting at one, capped at u32::MAX. New labels and concurrent calls must work without panics. It currently fails to build.',
'''pub fn stamp(items:&dashmap::DashMap<String,u32>,label:String)->u32{
    items.entry(label).or_insert(0);
    let mut slot=items.get_mut(&label).unwrap();
    *slot+=1;
    *slot
}''','items.entry(label).or_insert(0);\n    let mut slot=items.get_mut(&label).unwrap();\n    *slot+=1;', 'let mut slot=items.entry(label).or_default();\n    *slot=slot.saturating_add(1);',
'''#[test] fn witness(){let m=dashmap::DashMap::new();assert_eq!(stamp(&m,"s".into()),1);m.insert("x".to_string(),u32::MAX);assert_eq!(stamp(&m,"x".into()),u32::MAX);std::thread::scope(|s|{for _ in 0..4{s.spawn(||for _ in 0..1000{stamp(&m,"s".into());});}});assert_eq!(stamp(&m,"s".into()),4002);}''')

rs('halftone','Export pub fn ink(input: &[u8], threshold: u8) -> Vec<u8> with wasm-bindgen for a one-bit typesetter. Pack pixels >= threshold into bytes, first pixel most significant bit. Pad the low end with zeros. Empty input produces empty output.',
'''#[test] fn witness(){assert!(ink(&[],2).is_empty());assert_eq!(ink(&[9,8,1,0,8,0,1,9,8],8),[201,128]);assert_eq!(ink(&[0;8],0),[255]);}''',
'''#[wasm_bindgen::prelude::wasm_bindgen] pub fn ink(input:&[u8],threshold:u8)->Vec<u8>{input.chunks(8).map(|b|b.iter().enumerate().fold(0u8,|n,(i,&v)|n|(((v>=threshold) as u8)<<(7-i)))).collect()}''',wasm=True)
rs('contours','Export pub fn runs(depth:&[i16], cutoff:i16)->Vec<u32> for the browser via wasm-bindgen. Encode maximal contiguous spans strictly below cutoff as start,length pairs. The missing value i16::MIN always ends a run and is never included.',
'''#[test] fn witness(){assert!(runs(&[],0).is_empty());assert_eq!(runs(&[-3,-2,-1,0,-9,i16::MIN,-7,-3],-1),[0,2,4,1,6,2]);assert_eq!(runs(&[0,1,2],0),[] as [u32;0]);}''',
'''#[wasm_bindgen::prelude::wasm_bindgen] pub fn runs(depth:&[i16],cutoff:i16)->Vec<u32>{let mut o=Vec::new();let mut n=0;for (i,&z) in depth.iter().chain([&i16::MIN]).enumerate(){if z<cutoff && z!=i16::MIN{n+=1}else if n>0{o.extend([i as u32-n,n]);n=0}}o}''',wasm=True)


def typescript(name, contract, source, checks_js, fixed=None, mutate=None):
    ship=mutate is not None
    if ship:
        prompt=('Review this single TypeScript change for release against the stated contract. '
                'Return JSON with verdict PASS or FAIL and replacement. For PASS replacement must be null. '
                'For FAIL replacement must be the full corrected TypeScript source as a string preserving the exported API.')
    else:
        prompt=('Fix this production regression. Return the complete replacement file as one TypeScript block, preserving the exported API.')
    add(name,'shipping' if ship else 'ts_repair',prompt+'\n'+contract+'\n```ts\n'+source+'\n```',
        source=source,expected='FAIL' if fixed else 'PASS',test=checks_js,good=fixed or source,bad=source if fixed else mutate)

typescript('overprint','Show only the most recent plate requested, even if earlier successful loads arrive later. Ignore a failed request. Each viewer must have independent state.',
'''export function viewer(show:(s:string)=>void){return async (read:Promise<string>)=>{try{show(await read)}catch{}}}''',
'''const seen=[];const a=m.viewer(x=>seen.push(x)),b=m.viewer(x=>seen.push(x));let resolve,resolveB;const pending=a(new Promise(r=>resolve=r)),other=b(new Promise(r=>resolveB=r));await a(Promise.resolve("teal"));resolve("stale");resolveB("red");await Promise.all([pending,other]);if(String(seen)!=="teal,red")return false;const older=a(Promise.resolve("old"));await a(Promise.reject("x"));await older;return String(seen)==="teal,red";''',
'''export function viewer(show:(s:string)=>void){let last=0;return async(read:Promise<string>)=>{const n=++last;try{const s=await read;if(n===last)show(s)}catch{}}}''')
typescript('clay','In a SvelteKit reservation endpoint, an incoming positive-length half-open window [a,b) should conflict only with an overlapping booking for the specified studio. Adjacent windows are valid. Repair the exported validator.',
'''export function clash(rows:[string,number,number][],studio:string,a:number,b:number){return rows.some(([s,l,r])=>l<=b&&a<=r)}''',
'''const rows=[["N",5,7],["S",0,12]];return !m.clash(rows,"N",7,9)&&!m.clash(rows,"N",2,5)&&m.clash(rows,"N",4,9)&&m.clash(rows,"N",5,7)&&!m.clash(rows,"W",5,6);''',
'''export function clash(rows:[string,number,number][],studio:string,a:number,b:number){return rows.some(([s,l,r])=>s===studio&&l<b&&a<r)}''')
typescript('cursor','The changelog cursor after (t,k) uses time descending and, at equal time, ASCII key ascending. Exclude the cursor itself.',
'''export const after=(time:number,id:string,t:number,k:string)=>time<t||time===t&&id>=k;''',
'''return !m.after(8,"x",8,"x")&&m.after(8,"y",8,"x")&&m.after(7,"w",8,"x")&&!m.after(10,"z",8,"x")&&!m.after(8,"G",8,"x");''',
'''export const after=(time:number,id:string,t:number,k:string)=>time<t||time===t&&id>k;''',True)
typescript('folio','Return a new list of the first occurrence of each exhibition identifier in original order. Do not change the input list.',
'''export const folio=(ids:string[])=>[...new Set(ids)];''',
'''const a=["a","x","a","z","x"];const v=m.folio(a);return v!==a&&String(a)==="a,x,a,z,x"&&String(v)==="a,x,z"&&m.folio([]).length===0;''',mutate='export const folio=(a:string[])=>a;')
typescript('reserves','A revision with quantity zero means sold out. Null or undefined means retain the existing inventory. Return the effective inventory.',
'''export function available(current:number,patch?:number|null){return patch||current}''',
'''return m.available(3,0)===0&&m.available(9,null)===9&&m.available(1)===1&&m.available(0,7)===7;''',
'''export function available(current:number,patch?:number|null){return patch??current}''',True)
typescript('tilebank','Return a fresh array padded on its right with transparent zeroes to a multiple of four values. Already aligned inputs keep their length. Leave the caller array untouched.',
'''export function pad(v:number[]){const p=v.slice();while(p.length%4)p.push(0);return p}''',
'''for(let n=0;n<15;n++){const v=Array(n).fill(7),out=m.pad(v);if(v===out||v.length!==n||out.length!==Math.ceil(n/4)*4||out.some((x,i)=>x!==(i<n?7:0)))return false}return true;''',
mutate='export const pad=(x:number[])=>x;')
typescript('dispatch','At the edge of a deployment, tags must be deduplicated exactly. Lowercase and uppercase identifiers are distinct. Preserve input order and do not modify the source.',
'''export const tags=(names:string[])=>[...new Set(names.map(x=>x.toLowerCase()))];''',
'''const a=["Spin","spin","Ink","Spin"];const b=m.tags(a);return String(a)==="Spin,spin,Ink,Spin"&&String(b)==="Spin,spin,Ink"&&m.tags([]).length===0;''',
'''export const tags=(names:string[])=>[...new Set(names)];''',True)
typescript('pressline','When a page number is a positive safe integer return it as-is. Otherwise fall back to page one.',
'''export const page=(x:number)=>Number.isSafeInteger(x)&&x>0?x:1;''',
'''return m.page(7)===7&&[0,-3,1.6,Number.MAX_SAFE_INTEGER+1,Infinity,NaN].every(x=>m.page(x)===1);''',
mutate='export const page=(x:number)=>x;')

def agent(name,brief,tool,args):
    from run_20k_qwen_stress_replay import TOOLS
    add(name,'agent',brief,tool=tool,args=args)
    tasks[-1]['tools']=TOOLS

agent('bindery','Inspect the existing print dialog before we decide on a redesign. Read its source at /work/ivory/src/lib/Bindery.svelte now. Do nothing else.','read_file',{'file_path':'/work/ivory/src/lib/Bindery.svelte'})
agent('label','Make one edit to /work/shop/src/routes/+page.svelte. The unique visible string Reserve a studio must become Book the studio. No other changes.','edit',{'file_path':'/work/shop/src/routes/+page.svelte','old_string':'Reserve a studio','new_string':'Book the studio'})

def visual(name,track,brief,heading,button,output,*,engine='html',**extras):
    if engine=='html':
        artifact='one standalone HTML file in an html code block. Local ES module three and the GSAP global are available. No external requests.'
    else:
        artifact='one self-contained Svelte 5 component in a svelte code block. No external assets or dependencies.'
    prompt=(brief+f' Use a visible h1 reading "{heading}" and a native button with accessible name "{button}". '
        f'After activation show "{output}" as visible text. '
        'Give it a distinct visual identity. It must work at 360 and 1280 pixels, preserve keyboard operation, avoid horizontal scrolling and respect reduced motion. Return '+artifact)
    add(name,track,prompt,engine=engine,title=heading,button=button,output=output,**extras)

for name,title,brief,button,end in [
 ('clasp','Brass Index','Design an interactive 3D exploded view of a hinged book clasp for a conservation archive. Separate its two plates and two pins when activated. Give brass and enamel visually distinct finishes.','Separate','Separated'),
 ('observatory','Meridian No. 8','Build a midnight instrument for aligning three tilted brass orbital rings around a pearl. Align the rings on different axes into a single plane when activated.','Align','Aligned'),
 ('loom','Pleat Study','Present a sculptural folding screen as a bright Japanese studio study. Unfold its five connected hinged panels into a straight line when activated.','Unfold','Open')]:
    visual(name,'3d',brief+' Use real Three.js WebGL geometry with perspective, lighting and depth. The scene must be still at rest. Animate the physical change over 600 ms. The same button must reverse it, including mid-flight. Keep the scene in the first viewport.',''+title,button,end)

visual('register','motion','Make an interactive screen-print poster. Two tinted SVG layers start misregistered and travel into precise alignment over 650ms on click. The button reverses the travel, including midway. Keep the moving SVG in the first viewport.','Haute Presse','Register','In register',kind='svg')
visual('reel','motion','Create a GSAP animation that threads a strip of perforated film across the viewport over 650ms. A second click reverses it from its current position. Show the film as a large SVG in the first viewport.','Film Vault','Thread','Threaded',kind='gsap')
visual('strata','motion','Construct an editorial scroll story at least three viewport heights tall. A pinned SVG cross section grows from a hairline to a mountainous ridge continuously as you scroll and shrinks on the way back. The button at the top toggles contour labels.','Rock Archive','Labels','Contours on',kind='scroll')

for key,title,button,end,brief in [
 ('linen','Linen Library','Samples','Samples open','A quiet textile showroom. Reveal a swatch drawer featuring three named weaves.'),
 ('timetable','Pier 17','Next sailing','Pier 4 at 17:40','An industrial harbor departure board. Reveal a live-ticket detail pane.'),
 ('agenda','Midnight Salon','Programme','Reading room','A nocturnal literary event poster. Reveal the three-part programme.')]:
    visual(key,'layout',brief+' Present the revealed content in a modal dialog with an accessible name. Escape closes it, removes its content from view and returns focus to the opener. It must reopen.',title,button,end)
visual('copies','svelte','Repair a print counter that allows negative copies and stale totals. Start at 0. Add one per click up to 3, and a second button named "Remove" subtracts one down to 0. Display the exact running value in an output element as e.g. "Copies 0".','Proof Desk','Add','Copies 1',engine='svelte')
visual('seats','svelte','Build a workshop booking row that never permits duplicate registration. A single button changes to "Cancel" on activation. Cancel restores the original button and visible text "Open". Show the current state inside a live region.','Paper Lab','Join','Reserved',engine='svelte')
visual('flora','svelte','Fix a gallery filter that loses the selected section during rapid changes. Three native buttons named "Bark", "Seed" and "Leaf" select exactly one using aria-pressed. Start with Leaf selected. Render the selected name and count in an output element. Leaf has 7, Bark 4 and Seed 2.','Specimen File','Bark','Bark 4',engine='svelte')

if __name__=='__main__':
    assert len(tasks)==len(checks)==32
    for path,obj in [('briefs.jsonl',''.join(json.dumps(t,ensure_ascii=False)+'\n' for t in tasks)),
                     ('oracles.json',json.dumps(checks,ensure_ascii=False,indent=2)+'\n')]:
        (HERE/path).write_text(obj)

