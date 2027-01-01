"""Round 4 public briefs and private executable checks. Generate them before locking."""
from pathlib import Path
import json

HERE=Path(__file__).parent
briefs=[]
checks={}


def add(k,track,prompt,control,tools=None):
    if k in checks:raise ValueError(k)
    briefs.append(dict(id=k,track=track,prompt=prompt,**({'tools':tools} if tools else {})))
    checks[k]=control


def block(lang,code):
    return '```'+lang+'\n'+code+'\n```'


def rust(k,track,brief,good,a,b,test):
    assert good.count(a)==1
    bad=good.replace(a,b)
    if track=='rust_repair':
        brief+='\n'+block('rust',bad)
    deps='wasm-bindgen' if track=='wasm32' else 'Tokio (full), Axum, DashMap'
    add(k,track,brief+'\nDeliver the complete Rust 2024 library in one rust code fence. Keep the API. No unsafe code, warning suppression or compiler warnings. Dependencies available include '+deps+'.',
        dict(good=good,bad=bad,test=test))


rust('credits','rust_build',
 'Implement pub fn refund(used:&std::sync::atomic::AtomicU32,amount:u32)->u32 for a GPU quota. Atomically subtract up to the outstanding amount. Return the units actually refunded by this caller. Handle racing calls and zero balances.',
 '''pub fn refund(used:&std::sync::atomic::AtomicU32,amount:u32)->u32{
 use std::sync::atomic::Ordering;
 let previous=used.try_update(Ordering::AcqRel,Ordering::Acquire,|n|Some(n.saturating_sub(amount))).unwrap();
 previous.min(amount)
}''','previous.min(amount)','previous',
 '''#[test]fn witness(){use std::sync::atomic::{AtomicU32,Ordering};let a=AtomicU32::new(100);assert_eq!(refund(&a,0),0);
 let sum=std::thread::scope(|s|{let h:Vec<_>=(0..12).map(|_|s.spawn(||refund(&a,9))).collect();h.into_iter().map(|j|j.join().unwrap()).sum::<u32>()});
 assert_eq!(sum,100);assert_eq!(a.load(Ordering::Relaxed),0);assert_eq!(refund(&a,u32::MAX),0)}''')
rust('epochs','rust_build',
 'For a frame cache implement pub fn advance(cache:&dashmap::DashMap<u16,u64>,id:u16)->Option<u64>. Only existing entries advance. Saturate on overflow. Return the new epoch or None for a missing entry. Concurrent calls must serialize per key.',
 '''pub fn advance(cache:&dashmap::DashMap<u16,u64>,id:u16)->Option<u64>{let mut e=cache.get_mut(&id)?;*e=e.saturating_add(1);Some(*e)}''',
 'saturating_add','wrapping_add',
 '''#[test]fn witness(){let m=dashmap::DashMap::new();assert_eq!(advance(&m,1),None);assert!(m.is_empty());m.insert(4,u64::MAX);assert_eq!(advance(&m,4),Some(u64::MAX));m.insert(2,0);
 std::thread::scope(|s|{let h:Vec<_>=(0..10).map(|_|s.spawn(||advance(&m,2).unwrap())).collect();
 let mut v:Vec<_>=h.into_iter().map(|j|j.join().unwrap()).collect();v.sort();assert_eq!(v,(1..=10).collect::<Vec<_>>())});assert_eq!(*m.get(&2).unwrap(),10);}''')
rust('chord','rust_build',
 'Implement pub async fn collect_pair(a:tokio::sync::oneshot::Receiver<u32>,b:tokio::sync::oneshot::Receiver<u32>)->Option<(u32,u32)> to join two geometry jobs. Keep input order. As soon as either sender disappears without sending, return None even if the other remains pending.',
 '''pub async fn collect_pair(a:tokio::sync::oneshot::Receiver<u32>,b:tokio::sync::oneshot::Receiver<u32>)->Option<(u32,u32)>{tokio::try_join!(a,b).ok()}''',
 'tokio::try_join!(a,b).ok()','Some((a.await.ok()?,b.await.ok()?))',
 '''#[tokio::test]async fn witness(){use tokio::sync::oneshot::channel;
 for rev in [false,true]{let(held,wait)=channel();let(t,lost)=channel();drop(t);let f=if rev{collect_pair(wait,lost)}else{collect_pair(lost,wait)};
 assert_eq!(tokio::time::timeout(std::time::Duration::from_millis(400),f).await.unwrap(),None);assert!(held.is_closed());}
 let(x,a)=channel();let(y,b)=channel();y.send(5).unwrap();x.send(1).unwrap();assert_eq!(collect_pair(a,b).await,Some((1,5)))}''')
rust('parts','rust_build',
 'Write pub fn regions(values:&[u16])->Vec<(usize,usize)> for a binary mask editor. Emit half-open index spans of maximal adjacent nonzero samples, regardless of intensity changes. Preserve their order.',
 '''pub fn regions(values:&[u16])->Vec<(usize,usize)>{let mut out=Vec::new();let mut start=None;for(i,x)in values.iter().copied().chain([0]).enumerate(){if x>0{start.get_or_insert(i);}else if let Some(lo)=start.take(){out.push((lo,i))}}out}''',
 '.chain([0])','',
 '''#[test]fn witness(){assert!(regions(&[]).is_empty());for n in 0..1024{let v:Vec<u16>=(0..10).map(|i|if (n>>i)&1==0 {0}else{i+1}).collect();
 let mut ranges=Vec::new();let mut i=0;while i<v.len(){if v[i]==0{i+=1;continue}let start=i;while i<v.len()&&v[i]!=0{i+=1}ranges.push((start,i))}assert_eq!(regions(&v),ranges)}}''')
rust('window','rust_repair',
 'Fix the renderer slice helper. For a valid start, borrow up to n bytes from that offset. Oversized lengths and starts must never panic or wrap. Starts beyond the input yield an empty slice.',
 '''pub fn window(src:&[u8],start:usize,n:usize)->&[u8]{let lo=start.min(src.len()); &src[lo..lo.saturating_add(n).min(src.len())]}''',
 'lo.saturating_add(n)','(lo+n)',
 '''#[test]fn witness(){let v=[7,4,10,2];for i in [0,1,4,5,usize::MAX]{for n in [0,2,4,usize::MAX]{let x=window(&v,i,n);assert_eq!(x,v.iter().skip(i).copied().take(n).collect::<Vec<_>>());if !x.is_empty(){assert_eq!(x.as_ptr(),v[i..].as_ptr())}}}}''')
rust('replay','rust_repair',
 'Correct this undo stack so a redo only consumes the next item when its revision matches. Preserve every item if the stack is empty or its last revision differs. Return the original matching payload without cloning.',
 '''pub fn redo(stack:&mut Vec<(u64,String)>,id:u64)->Option<String>{if stack.last()?.0!=id{return None}stack.pop().map(|v|v.1)}''',
 'if stack.last()?.0!=id{return None}stack.pop().map(|v|v.1)','stack.pop().filter(|v|v.0==id).map(|v|v.1)',
 '''#[test]fn witness(){let mut v=Vec::new();assert_eq!(redo(&mut v,9),None);v.push((3,"a".into()));v.push((7,"layer".into()));let ptr=v.last().unwrap().1.as_ptr();assert_eq!(redo(&mut v,3),None);assert_eq!(v.len(),2);let a=redo(&mut v,7).unwrap();assert_eq!(a,"layer");assert_eq!(a.as_ptr(),ptr);assert_eq!(v,vec![(3,"a".into())]);}''')
rust('fanout','rust_repair',
 'Repair this reusable thumbnail factory. Each invocation must acquire its own shared source handle, then return a future which can be awaited after the factory drops. Keep the source bytes shared and count the occurrences of the supplied byte.',
 '''use std::{future::Future,pin::Pin,sync::Arc};
pub fn lookup(src:Arc<[u8]>)->impl Fn(u8)->Pin<Box<dyn Future<Output=usize>+Send>>{move|byte|{let data=Arc::clone(&src);Box::pin(async move{data.iter().filter(|&&v|v==byte).count()})}}''',
 'let data=Arc::clone(&src);','let data=src;',
 '''#[tokio::test]async fn witness(){let s:std::sync::Arc<[u8]>=std::sync::Arc::from([4,3,4]);let f=lookup(s.clone());let a=f(3);let b=f(4);drop(f);assert_eq!(std::sync::Arc::strong_count(&s),3);assert_eq!(tokio::join!(a,b),(1,2));assert_eq!(std::sync::Arc::strong_count(&s),1);}''')
rust('broadcast','rust_repair',
 'Fix an async event reader that treats a lagged Tokio broadcast receiver as closed. After lag, return the oldest remaining event. Return None only when no buffered messages remain and all senders have gone.',
 '''pub async fn event(rx:&mut tokio::sync::broadcast::Receiver<u32>)->Option<u32>{use tokio::sync::broadcast::error::RecvError;loop{match rx.recv().await{Ok(x)=>return Some(x),Err(RecvError::Lagged(_))=>continue,Err(RecvError::Closed)=>return None}}}''',
 '=>continue','=>return None',
 '''#[tokio::test]async fn witness(){let(t,mut r)=tokio::sync::broadcast::channel(2);for i in 1..=5{t.send(i).unwrap();}drop(t);assert_eq!(event(&mut r).await,Some(4));assert_eq!(event(&mut r).await,Some(5));assert_eq!(event(&mut r).await,None)}''')
rust('deltas','wasm32',
 'Expose pub fn deltas(a:&[i16])->Vec<i32> through wasm-bindgen for a stroke encoder. Return each sample minus its immediate predecessor, with exact signed results. The first sample produces no delta.',
 '''use wasm_bindgen::prelude::*;#[wasm_bindgen]pub fn deltas(a:&[i16])->Vec<i32>{a.windows(2).map(|p|i32::from(p[1])-i32::from(p[0])).collect()}''',
 'i32::from(p[1])-i32::from(p[0])','i32::from(p[1].wrapping_sub(p[0]))',
 '''#[test]fn witness(){assert!(deltas(&[]).is_empty());assert!(deltas(&[4]).is_empty());assert_eq!(deltas(&[-32768,32767,-32768,1,1]),[65535,-65535,32769,0]);}''')
rust('mono','wasm32',
 'Create a wasm-bindgen export pub fn mono(stereo:&[i16])->Vec<i16> that downmixes complete interleaved stereo pairs. Return the arithmetic mean rounded toward zero without overflow and discard a trailing orphan.',
 '''use wasm_bindgen::prelude::*;#[wasm_bindgen]pub fn mono(stereo:&[i16])->Vec<i16>{stereo.chunks_exact(2).map(|p|((i32::from(p[0])+i32::from(p[1]))/2)as i16).collect()}''',
 '/2','>>1',
 '''#[test]fn witness(){assert_eq!(mono(&[0,-1,-1,-2,32767,32767,-32768,-32768,5]),[0,-1,32767,-32768]);assert!(mono(&[4]).is_empty());assert!(mono(&[]).is_empty())}''')



def service(k,brief,good,bad,test,verdict=None):
    source=good if verdict=='PASS' else bad
    contract=('Supply one fixed TypeScript module as a ts code fence. Keep the public API.' if not verdict else
              'Return a JSON object only. Use exactly verdict (PASS or FAIL) and replacement (null for PASS, full corrected TypeScript source for FAIL). Preserve the public API.')
    add(k,'shipping' if verdict else 'ts_repair',brief+'\n'+block('ts',source)+'\n'+contract,
        dict(good=good,bad=bad,test=test,source=source,expected=verdict))


service('reorder','Fix the timeline operation. Move the item from index a to final index b. The result must always be a new array, even on invalid or fractional indices. Keep the source unchanged.',
 '''export function move(v:string[],a:number,b:number){const out=v.slice();if([a,b].every(x=>Number.isInteger(x)&&x>=0&&x<v.length)){const [s]=out.splice(a,1);out.splice(b,0,s)}return out}''',
 '''export function move(v:string[],a:number,b:number){v.splice(b,0,...v.splice(a,1));return v}''',
 '''const v=Object.freeze(["a","b","c"]);for(const [i,j,x] of [[0,2,"bca"],[2,0,"cab"],[0,0,"abc"],[-1,0,"abc"],[1,3,"abc"],[1,.5,"abc"],[NaN,1,"abc"]]){const w=m.move(v,i,j);if(w===v||w.join("")!==x)return false}return v.join("")==="abc"''')
service('unsubscribe','Fix the signal subscriber. Every registration must be independent, even for duplicate callback references. Its cleanup must be idempotent, leaving other subscriptions intact. fire() visits current registrations in insertion order.',
 '''export function bus(){const s=new Set<()=>void>();return {watch(fn:()=>void){const slot=()=>fn();s.add(slot);return ()=>{s.delete(slot)}},fire(){for(const fn of s)fn()}}}''',
 '''export function bus(){const s:(()=>void)[]=[];return {watch(fn:()=>void){s.push(fn);return ()=>{s.splice(s.indexOf(fn),1)}},fire(){s.forEach(f=>f())}}}''',
 '''const b=m.bus();let log="";const a=()=>log+="a";const x=b.watch(a),y=b.watch(()=>log+="b"),z=b.watch(a);b.fire();z();z();b.fire();x();x();b.fire();y();b.fire();return log==="abaabb"''')
service('coordinates','Audit snapping a signed pointer coordinate to its lower grid line. Cell size is a positive integer. Inputs have magnitude below 100000.',
 'export const snap=(x:number,cell:number)=>Math.floor(x/cell)*cell',
 'export const snap=(x:number,cell:number)=>Math.trunc(x/cell)*cell',
 'return [-7,-6,-1,0,2,8.5].every((x,i)=>m.snap(x,3)===[-9,-6,-3,0,0,6][i])','FAIL')
service('overlays','Review this overlay stack for release. Close every occurrence of the target string. Preserve order and the original array. Always return a new array.',
 'export const remove=(all:string[],id:string)=>all.filter(v=>v!==id)',
 'export const remove=(all:string[],id:string)=>all.splice(all.indexOf(id),1)',
 'const a=["z","x","z","a"],x=m.remove(a,"z"),y=m.remove(a,"v");return x.join("")==="xa"&&y!==a&&y.join("")==="zxza"&&a.join("")==="zxza"','PASS')
service('tickmath','Check the animation player. For any integer tick between -100000 and 100000 return the corresponding zero-based frame in a looping sequence of 1 to 999 frames. Negative ticks run backward.',
 'export const frame=(t:number,n:number)=>((t%n)+n)%n',
 'export const frame=(t:number,n:number)=>t%n',
 'for(let t=-27;t<=27;t++)for(let n=1;n<15;n++)if(m.frame(t,n)!==t-n*Math.floor(t/n))return false;return true','FAIL')
service('muteall','Audit this sound control. A track list counts as silenced only if it contains at least one track and every track is muted.',
 'export function silent(a:{muted:boolean}[]){return a.length>0&&a.every(t=>t.muted)}',
 'export function silent(a:{muted:boolean}[]){return a.every(t=>t.muted)}',
 'const on={muted:false},off={muted:true};return m.silent([])===false&&!m.silent([on])&&m.silent([off,off])&&!m.silent([off,on])','PASS')
service('centering','Does this layout helper center a badge inside a panel? Dimensions are positive finite pixel counts under 10000. Negative offsets and half pixels must survive.',
 'export function origin(w:number,b:number){return (w-b)/2}',
 'export function origin(w:number,b:number){return w-b/2}',
 'return m.origin(5,2)===1.5&&m.origin(2,4)===-1&&m.origin(4,4)===0','FAIL')
service('compaction','Review this command-history cleanup. Strip consecutive repeated numeric IDs. Keep later repeats if a different ID intervenes. IDs are safe integers. Keep the original input untouched.',
 'export const tidy=(a:number[])=>a.filter((x,i)=>i===0||x!==a[i-1])',
 'export const tidy=(a:number[])=>Array.from(new Set(a))',
 'const a=[0,0,1,1,0,2,2,2];return m.tidy(a).join()==="0,1,0,2"&&a.length===8&&m.tidy([]).length===0','PASS')

tools=json.loads((HERE.parent/'blind/briefs.jsonl').read_text().splitlines()[18])['tools']
add('inspect','agent','Use one file read for the entire /workspace/lumen/src/lib/transitions/iris.ts file. Do nothing else.',
    dict(tool='read_file',args=dict(file_path='/workspace/lumen/src/lib/transitions/iris.ts')),tools)
add('rewrite','agent','Make one edit to /workspace/catalog/src/components/Basket.svelte. The exact old text is "No items". The exact new text is "Your basket is empty". There is one match.',
    dict(tool='edit',args=dict(file_path='/workspace/catalog/src/components/Basket.svelte',old_string='No items',new_string='Your basket is empty')),tools)


def ui(k,track,title,button,output,brief,kind='toggle',component=False,**checks):
    component=component or track=='svelte'
    delivery=('Provide a single Svelte 5 component in one svelte fence. The app includes Svelte, three and gsap. Zero compiler warnings.' if component else
              'Provide one HTML document in one html fence. The host resolves the local three module and provides global gsap.')
    if track=='3d':brief+=' Use lit Three.js WebGL objects and a perspective camera. Move over 600ms, reversible mid-flight. Leave the scene still at the endpoints.'
    if track=='layout':brief+=' Use a named modal dialog. Keep focus inside, support Escape, restore trigger focus and allow reopening.'
    prompt=f'{brief} Use "{title}" as the h1 and "{button}" as the native button name. Display "{output}" only after activation. Keep artwork in view at 360px and 1280px without horizontal scrolling. Support keyboard and reduced motion. No external requests. {delivery}'
    add(k,track,prompt,dict(title=title,button=button,output=output,kind=kind,component=component,**checks))

ui('shutters','3d','Lightwell','Open slats','Slats open','Build an architectural study of six timber shutters that pivot in unison to expose an inner wall.')
ui('saturn','3d','Observatory No. 9','Separate','Rings apart','Present a ceramic planet with three colored rings. Separate the rings along the polar axis.')
ui('toolbox','3d','Casework','Draw','Drawer out','Show a blue enamel tool chest on a workbench. Slide the top drawer toward the viewer.')
ui('pennant','motion','Signal Post','Hoist','At masthead','Raise an SVG pennant to the masthead in 650ms using GSAP. Reverse on the same button, including mid-animation.','gsap')
ui('ferryboat','motion','Harbor Line','Depart','At north dock','Use a top-down SVG chart. Move a ferry from the south dock toward the north dock over 650ms. A second press reverses it from any point.')
ui('survey','motion','River Miles','Milestones','Markers on','Reveal a winding SVG river journey with scroll position over at least three screen heights. Keep the map pinned, show gradual progress both ways and use the button to show the markers.','scroll')
ui('foundry','layout','Open Studios','Workshop','Room Nine','Design a printmaking festival program. Show the studio location, workshop title "Soft Etching" and opening time "14:00" in the dialog.',details=['Soft Etching','14:00'])
ui('observing','layout','After Dark','Visit','North terrace','Build a night-sky walking tour page. In the dialog include meeting time "20:15" and step-free entry via "Ramp B".',details=['20:15','Ramp B'])
ui('bistro','layout','Coffee Archive','Origin','Lot 47','Make a coffee roaster product page. The dialog names the grower "Ana Silva" and flavor note "apricot".',details=['Ana Silva','apricot'])
ui('tickets','svelte','Box Office','Add two','Tickets 3','Fix a ticket counter. The output starts at Tickets 1. Buttons Add two and Remove two change it by two, bounded to 1 through 7.',initial='Tickets 1')
ui('curtain','svelte','Projection','Blackout','Dark','Fix a cinema toggle. A live status begins at Lit. Blackout changes to Restore. Restore must return the status and button to their initial values.',initial='Lit',undo='Restore')
ui('swatches','svelte','Pigment Index','Clay','Clay 12','An ink selector uses buttons Ash, Clay and Pine, with counts 5, 12 and 9. Only the selected button has aria-pressed true. Begin on Ash and show the active name and count in an output.',initial='Ash 5')
ui('tiles','3d','Tessera','Fan out','Tiles separated','Create a gallery of four overlapping glazed tiles. Spread them across a horizontal rail.',component=True)
ui('pointer','motion','Dispatch','Send','Delivered','Repair an SVG postal sorter. Animate the envelope sliding to the far end of its conveyor for 650ms and reverse from its current location on repeat clicks.',component=True)
ui('habitat','layout','Wetlands','Bird hide','Lookout A','Design a field guide to a wetland bird hide. Include "Reed path" and the opening time "06:30" in the dialog.',component=True,details=['Reed path','06:30'])
ui('capture','svelte','Frame Store','Freeze','Frozen','Repair a preview control. A live status starts at Running. Freeze changes its own name to Resume. Resume must restore both initial values.',initial='Running',undo='Resume',component=True)

for k,path,goal,source,expected,test in [
 ('nearclip','src/lib/depth.ts','Accept depth z only when strictly between the two values near and far. Accept no values for equal or reversed planes. All values are finite.',
 'export const inside=(z:number,near:number,far:number)=>z>near&&z<far','PASS',
 'return m.inside(4,3,5)&&!m.inside(3,3,5)&&!m.inside(5,3,5)&&!m.inside(2,4,1)&&!m.inside(4,4,4)'),
 ('sheets','src/lib/atlas.ts','Return the zero-based column of sprite i for an atlas with n columns, counted from the left. i is a nonnegative safe integer and n is a positive safe integer.',
 'export const column=(i:number,n:number)=>Math.floor(i/n)','FAIL',
 'return [0,1,4,5,22].every((n,j)=>m.column(n,4)===[0,1,0,1,2][j])&&m.column(17,1)===0')]:
    add(k,'review',f'Release review of {path}. {goal}\n'+block('ts',source)+'\nReply only with JSON containing verdict (PASS or FAIL), escalation_reason (null), findings (array), patches (array of file, search and replace objects) and regression_test_patch (string or null). Clean files require empty arrays and a null test. For blockers supply evidence, an applicable patch and a runnable TypeScript assertion that throws on failure. The module functions are in scope. No test framework.',
        dict(source=source,expected=expected,file=path,test=test))

if __name__=='__main__':
    assert len(checks)==len(briefs)==38
    (HERE/'briefs.jsonl').write_text(''.join(json.dumps(t,ensure_ascii=False)+'\n' for t in briefs))
    (HERE/'private.json').write_text(json.dumps(checks,indent=2)+'\n')

