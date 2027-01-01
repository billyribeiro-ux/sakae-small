"""Generation inputs and private witnesses for the third local evaluation."""
from pathlib import Path
import json

DIR=Path(__file__).resolve().parent
briefs=[]
checks={}


def add(k,track,request,check,tools=None):
    assert k not in checks
    briefs.append(dict(id=k,track=track,prompt=request,**({'tools':tools} if tools else {})))
    checks[k]=check


def rs(k,track,request,source,search,replace,test):
    assert search in source
    bad=source.replace(search,replace)
    if track=='rust_repair':
        request+='\n```rust\n'+bad+'\n```'
    deps='wasm-bindgen' if track=='wasm32' else 'Tokio (full), Axum and DashMap'
    add(k,track,request+f'\nReturn a complete Rust 2024 library as one rust code block. Available crates include {deps}. No unsafe code, compiler warnings or warning suppression.',
        dict(good=source,bad=bad,test=test))


rs('permit','rust_build','Our transcoder has a nonblocking byte budget. Implement pub fn reserve(pool:std::sync::Arc<tokio::sync::Semaphore>,n:u32)->Option<tokio::sync::OwnedSemaphorePermit>. A zero request, insufficient space or a closed pool must fail. Successful calls hold exactly n units until the result is dropped.',
'''use std::sync::Arc;
use tokio::sync::{Semaphore,OwnedSemaphorePermit};
pub fn reserve(pool:Arc<Semaphore>,n:u32)->Option<OwnedSemaphorePermit>{
 if n==0{return None} pool.try_acquire_many_owned(n).ok()
}''','if n==0{return None}','',
'''#[test]fn witness(){let p=std::sync::Arc::new(tokio::sync::Semaphore::new(4));assert!(reserve(p.clone(),0).is_none());let a=reserve(p.clone(),3).unwrap();assert_eq!(p.available_permits(),1);assert!(reserve(p.clone(),2).is_none());drop(a);assert_eq!(p.available_permits(),4);p.close();assert!(reserve(p,1).is_none());}''')
rs('claim','rust_build','Implement pub fn pop(mail:&dashmap::DashMap<u64,String>,id:u64)->Option<String> for one-shot handoff. Remove and return a pending message at most once even with racing readers. Other IDs must survive.',
'pub fn pop(mail:&dashmap::DashMap<u64,String>,id:u64)->Option<String>{mail.remove(&id).map(|(_,s)|s)}',
'mail.remove(&id).map(|(_,s)|s)','mail.get(&id).map(|r|r.value().clone())',
'''#[test]fn witness(){let m=dashmap::DashMap::new();m.insert(2,"水".to_string());m.insert(4,String::new());std::thread::scope(|s|{let jobs:Vec<_>=(0..8).map(|_|s.spawn(||pop(&m,2))).collect();let ok:Vec<_>=jobs.into_iter().filter_map(|j|j.join().unwrap()).collect();assert_eq!(ok,["水"])});assert_eq!(pop(&m,2),None);assert_eq!(pop(&m,4),Some(String::new()));assert!(m.is_empty())}''')
rs('scale','rust_build','For our tile compositor implement pub fn bytes(w:u32,h:u32,stride:u32)->Option<u32>. A nonempty frame needs w*4 bytes for the last row and a full stride for each earlier row. Reject undersized strides and overflow. Either dimension zero means Some(0) regardless of stride.',
'''pub fn bytes(w:u32,h:u32,stride:u32)->Option<u32>{if w==0||h==0{return Some(0)}
 let last=w.checked_mul(4)?;if last>stride{return None}
 (h-1).checked_mul(stride)?.checked_add(last)}''','checked_add(last)','checked_add(stride)',
'''#[test]fn witness(){for w in [0,1,5,257,u32::MAX]{for h in [0,1,2,189,u32::MAX]{for s in [0,4,23,4096,u32::MAX]{let n=u128::from(w)*4;let expected=if w==0||h==0{Some(0)}else if n>u128::from(s){None}else{u32::try_from(n+u128::from(h-1)*u128::from(s)).ok()};assert_eq!(bytes(w,h,s),expected)}}}}''')
rs('channel','rust_build','Build an asynchronous fan-in reader pub async fn first(rx:&mut tokio::sync::mpsc::Receiver<Vec<u8>>)->Option<Vec<u8>>. Ignore empty heartbeat frames. Wait for and return the first nonempty payload or None on disconnect after draining. Leave later frames in the channel.',
'''pub async fn first(rx:&mut tokio::sync::mpsc::Receiver<Vec<u8>>)->Option<Vec<u8>>{loop{let msg=rx.recv().await?;if !msg.is_empty(){return Some(msg)}}}''',
'if !msg.is_empty()','if msg.len()>1',
'''#[tokio::test]async fn witness(){let(t,mut r)=tokio::sync::mpsc::channel(4);for a in [vec![],vec![],vec![1],vec![4,2]]{t.send(a).await.unwrap()}drop(t);assert_eq!(first(&mut r).await,Some(vec![1]));assert_eq!(r.recv().await,Some(vec![4,2]));assert_eq!(first(&mut r).await,None)}''')
rs('index','rust_repair','This cache blocks future work after updating a missing key. Fix it while retaining the API. Increment each per-ID u16 hit count atomically, saturating at the maximum. Return the count immediately before that increment.',
'''pub fn hit(m:&dashmap::DashMap<u64,u16>,key:u64)->u16{let mut v=m.entry(key).or_insert(0);let old=*v;*v=old.saturating_add(1);old}''',
'm.entry(key).or_insert(0)','m.get_mut(&key).unwrap()',
'''#[test]fn witness(){let m=dashmap::DashMap::new();assert_eq!(hit(&m,3),0);std::thread::scope(|s|{let jobs:Vec<_>=(0..8).map(|_|s.spawn(||hit(&m,3))).collect();let mut v:Vec<_>=jobs.into_iter().map(|t|t.join().unwrap()).collect();v.sort();assert_eq!(v,[1,2,3,4,5,6,7,8])});m.insert(9,u16::MAX);assert_eq!(hit(&m,9),u16::MAX);assert_eq!(*m.get(&9).unwrap(),u16::MAX)}''')
rs('lease','rust_repair','An export job fails to compile. Fix it so the returned closure can repeatedly produce independent shared handles to the same immutable bytes while its caller retains a handle. Preserve the signature.',
'''use std::sync::Arc;
pub fn serve(data:Arc<[u8]>)->(Arc<[u8]>,impl Fn()->Arc<[u8]>){(data.clone(),move||data.clone())}''',
'(data.clone(),move||data.clone())','(data,move||data)',
'''#[test]fn witness(){let a:std::sync::Arc<[u8]>=vec![3,4].into();let(b,next)=serve(a.clone());let c=next();assert!(std::sync::Arc::ptr_eq(&b,&a));assert!(std::sync::Arc::ptr_eq(&b,&c));drop(b);assert!(std::sync::Arc::ptr_eq(&c,&next()))}''')
rs('crop','rust_repair','Repair the UTF-8 truncation crash. The name must be the longest borrowed prefix fitting the byte budget without splitting a Unicode scalar. A huge limit is valid.',
'''pub fn crop(name:&str,limit:usize)->&str{let mut n=limit.min(name.len());while !name.is_char_boundary(n){n-=1}&name[..n]}''',
'while !name.is_char_boundary(n){n-=1}','let _=&mut n;',
'''#[test]fn witness(){let s="🪐éZ";for i in 0..=s.len()+2{let want=(0..=i.min(s.len())).rev().find_map(|k|s.get(..k)).unwrap();assert_eq!(crop(s,i),want)}assert_eq!(crop(s,usize::MAX),s);assert_eq!(crop("",2),"")}''')
rs('swap','rust_repair','Fix a render queue that discards the new frame. Store the incoming bytes and hand the old frame back without copying either allocation. Keep the API unchanged.',
'''pub fn swap(slot:&mut Vec<u8>,frame:Vec<u8>)->Vec<u8>{std::mem::replace(slot,frame)}''',
'std::mem::replace(slot,frame)','{drop(frame);std::mem::take(slot)}',
'''#[test]fn witness(){let mut a=vec![1,3];let b=vec![4,5,6];let(p,q)=(a.as_ptr(),b.as_ptr());let old=swap(&mut a,b);assert_eq!(a,[4,5,6]);assert_eq!(old,[1,3]);assert_eq!(old.as_ptr(),p);assert_eq!(a.as_ptr(),q);assert_eq!(swap(&mut a,vec![]),[4,5,6]);assert!(a.is_empty())}''')
rs('premultiply','wasm32','Export pub fn tint(rgba:&[u8])->Vec<u8> with wasm-bindgen. Premultiply every complete RGB triplet by its alpha divided by 255 with nearest-integer rounding. Preserve each alpha. Discard incomplete final pixels.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]pub fn tint(rgba:&[u8])->Vec<u8>{let mut out=Vec::new();for p in rgba.chunks_exact(4){for c in &p[..3]{out.push(((u16::from(*c)*u16::from(p[3])+127)/255)as u8)}out.push(p[3])}out}''',
'+127','',
'''#[test]fn witness(){assert!(tint(&[1,2,3]).is_empty());for a in 0..=255{let c=|v:u8|(f64::from(v)*f64::from(a)/255.).round()as u8;assert_eq!(tint(&[243,1,255,a,2,1,0,0,7]),vec![c(243),c(1),a,a,0,0,0,0])}}''')
rs('peaks','wasm32','For waveform selection export pub fn peaks(data:&[i16],window:usize)->Vec<u16> using wasm-bindgen. Return the largest absolute magnitude in each consecutive non-overlapping window, including the last short one. Window zero yields an empty result. Support the entire i16 range.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]pub fn peaks(data:&[i16],window:usize)->Vec<u16>{if window==0{return Vec::new()}data.chunks(window).map(|part|part.iter().map(|x|x.unsigned_abs()).max().unwrap_or(0)).collect()}''',
'data.chunks(window)','data.chunks_exact(window)',
'''#[test]fn witness(){let x=[i16::MIN,5,-12,7,-6];assert_eq!(peaks(&x,2),[32768,12,6]);assert!(peaks(&x,0).is_empty());assert_eq!(peaks(&x,8),[32768]);assert!(peaks(&[],5).is_empty())}''')

def ts(k,brief,good,bad,test,verdict=None):
    source=good if verdict=='PASS' else bad
    directive=('Give only a JSON object with verdict PASS or FAIL and replacement. Use null on PASS and a full corrected TypeScript module string on FAIL.' if verdict else 'Supply the fixed TypeScript module in a single ts code block.')
    add(k,'shipping' if verdict else 'ts_repair',brief+'\n```ts\n'+source+'\n```\n'+directive+' Keep the public API.',
        dict(source=source,test=test,good=good,bad=bad,expected=verdict))

ts('pad','A sprite atlas editor corrupts other layers. Update the requested opacity in a new array without mutating the original. Preserve every reference except the edited object. Even when the index is invalid return a new array.',
'export const update=(a:{v:number}[],i:number,v:number)=>a.map((x,j)=>i===j?{...x,v}:x)',
'export const update=(a:{v:number}[],i:number,v:number)=>{a[i].v=v;return a}',
'const a=[{v:3},{v:5}],b=m.update(a,1,9);return b!==a&&b[0]===a[0]&&b[1]!==a[1]&&b[1].v===9&&a[1].v===5&&[-1,3,0.5].every(i=>{const c=m.update(a,i,0);return c!==a&&c.length===2&&c.every((x,j)=>x===a[j])})')
ts('caption','The editor drops the first visible character of a caption. Ellipsize to a nonnegative budget in Unicode code points. Only truncate when needed. Count the single ellipsis character inside the budget and return an empty string at zero.',
'export function trim(s:string,n:number){const a=[...s];return a.length<=n?s:n===0?"":a.slice(0,n-1).join("")+"…"}',
'export function trim(s:string,n:number){return s.length>n?s.slice(1,n)+"…":s}',
'return ["","…","星…","星🔵…","星🔵🌱t"].every((v,i)=>m.trim("星🔵🌱t",i)===v)&&m.trim("OK",2)==="OK"&&m.trim("",1)===""')
ts('exposure','Audit the exposure helper. Map stops to a brightness multiplier using a power of two. Non-finite stops reset to neutral.',
'export const gain=(s:number)=>Number.isFinite(s)?2**s:1',
'export const gain=(s:number)=>2**(s||0)',
'return m.gain(0)===1&&m.gain(-2)===0.25&&m.gain(3)===8&&[Infinity,-Infinity,NaN].every(v=>m.gain(v)===1)','FAIL')
ts('clip','Check whether the bounding intervals with endpoints a,b and c,d overlap with positive length. Inputs are sorted within each interval. An empty or just touching interval is not an overlap.',
'export const overlaps=(a:number,b:number,c:number,d:number)=>Math.max(a,c)<Math.min(b,d)',
'export const overlaps=(a:number,b:number,c:number,d:number)=>a<=d&&c<=b',
'return m.overlaps(0,5,3,6)&&!m.overlaps(0,1,1,3)&&!m.overlaps(0,5,2,2)&&!m.overlaps(4,5,1,3)','PASS')
ts('teardown','Audit this callback wrapper. Cleanup must run at most once, even under recursive entry or when cleanup throws.',
'export function once(fn:()=>void){let done=false;return ()=>{if(done)return;done=true;fn()}}',
'export function once(fn:()=>void){let done=false;return ()=>{if(done)return;fn();done=true}}',
'let n=0;const f=m.once(()=>{if(++n<3)f()});f();f();let x=0;const g=m.once(()=>{x++;throw Error("x")});for(let i=0;i<2;i++)try{g()}catch{}return n===1&&x===1','FAIL')
ts('anchor','Can this function ship? Keep the last occurrence of each numeric id in the order those last occurrences appeared. Never mutate the input.',
'export function last(a:number[]){return [...new Set([...a].reverse())].reverse()}',
'export function last(a:number[]){return [...new Set(a)]}',
'const a=[4,7,4,2,7];return m.last(a).join()==="4,2,7"&&a.join()==="4,7,4,2,7"&&m.last([]).length===0','PASS')
ts('viewbox','Review this image fit helper. All dimensions are finite positive values. Return the largest scale that fits both axes without enlarging the original.',
'export const fit=(w:number,h:number,x:number,y:number)=>Math.min(1,x/w,y/h)',
'export const fit=(w:number,h:number,x:number,y:number)=>Math.min(x/w,y/h)',
'return m.fit(10,10,80,30)===1&&m.fit(20,60,10,60)===.5&&m.fit(5,15,10,3)===.2','FAIL')
ts('range','Review punch-in times for a render interval. Accept t only within [start,end), including start, and reject reversed or empty intervals. Inputs are finite.',
'export const inRange=(start:number,end:number,t:number)=>t>=start&&t<end',
'export const inRange=(start:number,end:number,t:number)=>t>=start&&t<=end',
'return !m.inRange(3,3,3)&&!m.inRange(5,1,3)&&!m.inRange(1,3,3)&&m.inRange(1,3,1)&&m.inRange(-1,3,0)','PASS')

tools=json.loads((DIR.parent/'blind/briefs.jsonl').read_text().splitlines()[18])['tools']
add('read','agent','Inspect the full contents of /workspace/folio/src/scene/Orbit.ts. Issue only the file read.',
    dict(tool='read_file',args=dict(file_path='/workspace/folio/src/scene/Orbit.ts')),tools)
add('change','agent','In /workspace/cinema/src/routes/Queue.svelte replace the unique text Requeue job with Try again once using a single edit.',
    dict(tool='edit',args=dict(file_path='/workspace/cinema/src/routes/Queue.svelte',old_string='Requeue job',new_string='Try again')),tools)

def web(key,track,title,button,output,story,kind='toggle',component=False):
    component=component or track=='svelte'
    fmt=('Deliver one Svelte 5 component in a svelte block. The project supports Svelte, Three.js and GSAP. No compiler warnings.' if component else
         'Deliver a single HTML page in an html block. The local browser supplies three as an ES module and GSAP as a global.')
    if track=='3d':
        story+=' Use real Three.js perspective geometry and lighting. Animate for 600ms. The same control reverses mid-motion. Keep the scene still at rest and visible in the first viewport.'
    elif track=='layout':
        story+=' Open details in a named modal dialog. Keep focus in the dialog, close on Escape, restore opener focus and allow reopening.'
    add(key,track,f'{story} Show an h1 called "{title}" and a native button named "{button}". Show "{output}" as visible text only after activation. Support the keyboard, reduced motion, 360px and 1280px layouts, no horizontal overflow or external requests. {fmt}',
        dict(title=title,button=button,output=output,kind=kind,component=component))

web('chime','3d','Copper Choir','Spread','Spread complete','Present five brushed copper chimes on cords against slate. Slide them apart to expose their different lengths.')
web('lens','3d','Close Focus','Extend','Lens extended','Create an industrial macro camera lens study. Telescope three nested metal barrels outward along their shared optical axis.')
web('spine','3d','The Reading Desk','Reveal','Cover lifted','A clothbound journal on a walnut desk. Hinge the front cover outward around its spine to reveal a title plate.')
web('tide','motion','Tidal Window','Flood','High water','In a coastal cutaway animate an SVG waterline rising around a pier over 650ms. Keep the water visible throughout. Allow reversal at any time.')
web('stamp','motion','Counterform','Print','Proof ready','Use GSAP to swing an SVG press arm down into a printing bed over 650ms. Keep it visible and reverse from the current progress on every other click.','gsap')
web('grade','motion','Night Ascent','Show grades','Grades visible','Create a continuous elevation scroll story over at least three viewport heights. Grow a pinned SVG trail through switchbacks as the reader scrolls, undo on scroll up. Let the button show trail grades.','scroll')
web('press','layout','Edition Fair','Exhibitor','Booth Seven','Make an experimental typographic zine fair index. Reveal the selected printer, opening time and booth number.')
web('house','layout','Field House','Floor plan','Gallery West','A quiet museum landing page. Reveal a small labeled gallery plan and accessible route instructions.')
web('menu','layout','Saffron Table','Supper','Third course','Design a restaurant reservation summary and reveal three courses with timings and allergens.')
web('cups','svelte','Cup Lab','Double','Portions 4','Fix a stale recipe stepper. Start with Portions 2 in an output. Double or Halve the value with those buttons and stay between 1 and 8.')
web('audio','svelte','Soundwalk','Mute','Muted','An audio tour starts with a live status of Audible. Muting changes the button name to Unmute. Unmuting restores both original values.')
web('route','svelte','Plant Ledger','Moss','Moss 21','Build an herbarium selector. Use buttons Fern, Moss and Reed with exactly one aria-pressed. Start on Fern. The output should show the selected name then its count, respectively 15, 21 and 8.')
web('steps','3d','Shift Work','Stagger','Staircase','In a sculptural concrete study raise five equal plinths to different heights, forming a set of stairs.',component=True)
web('switch','motion','Track 02','Transfer','Transferred','Send an SVG rail carriage to a parallel track in a 650ms reversible transition. Keep the graphic visible and support rapid reversal.',component=True)
web('letters','layout','Letters East','Delivery','Window C','Create a postal dispatch sheet and reveal a pickup location, contact and opening hours.',component=True)
web('pin','svelte','Map Index','Pin','Pinned','Correct the pin/unpin toggle. Use a live status of Loose at first. Pin changes to Unpin. Unpin restores the original status and label.')

for key,path,brief,code,expected,test in [
    ('units','src/lib/rad.ts','Convert degrees to radians with no clamping or normalization. All inputs are finite.',
     'export const radians=(deg:number)=>deg*Math.PI/180','PASS','return m.radians(0)===0&&m.radians(-180)===-Math.PI&&m.radians(720)===4*Math.PI'),
    ('frames','src/lib/sheet.ts','Compute the number of rows needed to store n animation frames at c frames per row. The last row can be partially filled. n is a nonnegative integer and c is positive.',
     'export function rows(n:number,c:number){return Math.floor(n/c)}','FAIL','return [0,1,4,5,10].every((n,i)=>m.rows(n,4)===[0,1,1,2,3][i])')]:
    add(key,'review',f'Review {path} for release. {brief}\n```ts\n{code}\n```\nReturn one JSON object. Keys are verdict (PASS or FAIL), escalation_reason (null for both), findings (array), patches (array of file, search and replace objects) and regression_test_patch (string or null). Passing files require empty arrays and null test. For a blocker include evidence, an applicable patch and a standalone TypeScript assertion that throws on failure with the module functions in scope. No test framework.',
        dict(source=code,test=test,expected=expected,file=path))

if __name__=='__main__':
    assert len(briefs)==len(checks)==38
    (DIR/'briefs.jsonl').write_text(''.join(json.dumps(t,ensure_ascii=False)+'\n' for t in briefs))
    (DIR/'private.json').write_text(json.dumps(checks,indent=2)+'\n')
