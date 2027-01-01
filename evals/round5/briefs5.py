"""Round five. Only the public file is sent to inference. Oracle code is used by the verifier."""
import json
from pathlib import Path
HERE=Path(__file__).parent
public=[]
hidden={}


def add(key,track,question,oracle,tools=None):
    if key in hidden:raise ValueError(key)
    public.append(dict(id=key,track=track,prompt=question,**({'tools':tools} if tools else {})))
    hidden[key]=oracle


def fence(lang,text):
    return '```'+lang+'\n'+text+'\n```'


def rust(key,track,question,source,needle,repl,test):
    assert source.count(needle)==1
    bad=source.replace(needle,repl)
    if track=='rust_repair':question+='\n'+fence('rust',bad)
    deps='wasm-bindgen' if track=='wasm32' else 'Tokio (full), Axum and DashMap'
    add(key,track,question+f'\nReturn one rust fence containing the Rust 2024 library with the requested public API at crate root. No unsafe code or warnings. Available dependencies include {deps}.',
        dict(good=source,bad=bad,test=test))


rust('reserve','rust_build',
'In a tile allocator, write pub fn reserve(next:&std::sync::atomic::AtomicU32,n:u32)->Option<u32>. Claim n consecutive tile numbers atomically. On success return the first number and advance next by n. Zero length or overflow must fail without changing next, even when several threads compete.',
'''pub fn reserve(next:&std::sync::atomic::AtomicU32,n:u32)->Option<u32>{
 use std::sync::atomic::Ordering;
 if n==0{return None}
 next.try_update(Ordering::AcqRel,Ordering::Acquire,|x|x.checked_add(n)).ok()
}''','x.checked_add(n)','Some(x.wrapping_add(n))',
'''#[test]fn witness(){
 use std::sync::atomic::{AtomicU32,Ordering};
 let x=AtomicU32::new(u32::MAX-72);assert_eq!(reserve(&x,0),None);
 let mut found=std::thread::scope(|s|{
 let joins:Vec<_>=(0..18).map(|_|s.spawn(||reserve(&x,6))).collect();
 joins.into_iter().filter_map(|j|j.join().unwrap()).collect::<Vec<_>>()});
 found.sort();assert_eq!(found,(0..12).map(|i|u32::MAX-72+i*6).collect::<Vec<_>>());
 assert_eq!(x.load(Ordering::Relaxed),u32::MAX);assert_eq!(reserve(&x,1),None);
}''')
rust('deadlines','rust_build',
'''Implement pub async fn receive(rx:&mut tokio::sync::mpsc::Receiver<u32>, limit:std::time::Duration)->Result<u32,&'static str> for the rendering queue. Deliver a queued value even at a zero time limit. Distinguish timeout ("busy") from channel end ("gone"). After timeout the receiver remains usable.''',
'''pub async fn receive(rx:&mut tokio::sync::mpsc::Receiver<u32>,limit:std::time::Duration)->Result<u32,&'static str>{
 tokio::time::timeout(limit,rx.recv()).await.map_err(|_|"busy")?.ok_or("gone")
}''','map_err(|_|"busy")','map_err(|_|"gone")',
'''#[tokio::test]async fn witness(){use std::time::Duration;let (s,mut r)=tokio::sync::mpsc::channel(2);
 let t=Duration::from_millis(12);assert_eq!(receive(&mut r,t).await,Err("busy"));
 s.send(84).await.unwrap();s.send(37).await.unwrap();drop(s);
 assert_eq!(receive(&mut r,Duration::ZERO).await,Ok(84));assert_eq!(receive(&mut r,t).await,Ok(37));assert_eq!(receive(&mut r,t).await,Err("gone"));}''')
rust('paintorder','rust_build',
'For a compositor implement pub fn runs(keys:&[u32])->Vec<(u32,usize)> returning (key, position of its last occurrence) for each distinct key, ordered by its first appearance. Nonadjacent repeats belong to the same key.',
'''pub fn runs(keys:&[u32])->Vec<(u32,usize)>{
 let mut map=std::collections::HashMap::new();
 let mut out=Vec::new();
 for (i,&x) in keys.iter().enumerate(){let slot=*map.entry(x).or_insert_with(||{out.push((x,i));out.len()-1});out[slot]=(x,i);}
 out
}''','out[slot]=(x,i);','let _=slot;',
'''#[test]fn witness(){
 for mut code in 0..729 {let keys:Vec<u32>=(0..6).map(|_|{let d=code%3;code/=3;d}).collect();
 let mut ref_v=Vec::new();for &k in &keys{if !ref_v.iter().any(|&(v,_)|v==k){ref_v.push((k,keys.iter().rposition(|x|*x==k).unwrap()))}}
 assert_eq!(runs(&keys),ref_v)}
 assert_eq!(runs(&[u32::MAX,0,u32::MAX]),[(u32::MAX,2),(0,1)]);assert!(runs(&[]).is_empty())
}''')
rust('detach','rust_build',
'Create pub fn detach(m:&dashmap::DashMap<String,Vec<u8>>, key:&str, expected:&[u8])->Option<Vec<u8>>. Remove and return the owned buffer, without copying, only if its current contents match exactly. The operation must be atomic for the key and safe for competing callers.',
'''pub fn detach(m:&dashmap::DashMap<String,Vec<u8>>,key:&str,expected:&[u8])->Option<Vec<u8>>{
 m.remove_if(key,|_,v|v.as_slice()==expected).map(|(_,v)|v)
}''','v.as_slice()==expected','v.len()==expected.len()',
'''#[test]fn witness(){let m=dashmap::DashMap::new();let x=vec![0,3,0];let addr=x.as_ptr();m.insert("tile".to_string(),x);
 assert_eq!(detach(&m,"tile",&[0,1,0]),None);
 let found=std::thread::scope(|s|{let h:Vec<_>=(0..9).map(|_|s.spawn(||detach(&m,"tile",&[0,3,0]))).collect();
 h.into_iter().filter_map(|j|j.join().unwrap()).collect::<Vec<_>>()});
 assert_eq!(found,[vec![0,3,0]]);assert_eq!(found[0].as_ptr(),addr);assert!(m.is_empty())
}''')
rust('headroom','rust_repair',
'This caption elision helper panics in the middle of multibyte characters. Return the longest borrowed prefix whose UTF-8 encoding fits the byte budget. Do not add an ellipsis.',
'pub fn prefix(s:&str,budget:usize)->&str{&s[..s.floor_char_boundary(budget)]}',
's.floor_char_boundary(budget)','budget.min(s.len())',
'''#[test]fn witness(){for s in ["","é","漢aé","⛵🛰💡z"]{for n in (0..=s.len()).chain([usize::MAX]){
 let end=(0..=s.len()).rev().find(|i|*i<=n&&s.is_char_boundary(*i)).unwrap();
 assert_eq!(prefix(s,n),&s[..end]);assert_eq!(prefix(s,n).as_ptr(),s.as_ptr());}}}''')
rust('requeue','rust_repair',
'Repair the retry path for a full channel. A successful send consumes the job and returns Ok(()). On either Full or Closed, return the original job unchanged in Err. This synchronous function must never block.',
'''pub fn enqueue(sender:&tokio::sync::mpsc::Sender<String>,job:String)->Result<(),String>{
 sender.try_send(job).map_err(|error|error.into_inner())
}''','error.into_inner()','error.to_string()',
'''#[test]fn witness(){let (tx,mut rx)=tokio::sync::mpsc::channel(1);assert_eq!(enqueue(&tx,"one".into()),Ok(()));
 let src="two".to_string();let addr=src.as_ptr();let back=enqueue(&tx,src).unwrap_err();assert_eq!(back,"two");assert_eq!(back.as_ptr(),addr);
 assert_eq!(rx.try_recv().unwrap(),"one");drop(rx);assert_eq!(enqueue(&tx,back),Err("two".into()));}''')
rust('duplex','rust_repair',
'Repair the asset routing table so redirecting a missing key leaves it alone. A present key moves only to an unoccupied, different destination. Return true exactly on a move. Never copy payload bytes.',
'''pub fn redirect(routes:&mut std::collections::BTreeMap<u32,Vec<u8>>,from:u32,to:u32)->bool{
 if routes.contains_key(&to){return false}
 let Some(v)=routes.remove(&from) else{return false};
 routes.insert(to,v);true
}''','if routes.contains_key(&to){return false}','',
'''#[test]fn witness(){let mut m=std::collections::BTreeMap::from([(2,vec![1]),(5,vec![8])]);
 let before=m.clone();let p=m[&2].as_ptr();for (a,b) in [(2,2),(2,5),(8,0),(9,2)]{assert!(!redirect(&mut m,a,b));assert_eq!(m,before)}
 assert!(redirect(&mut m,2,0));assert_eq!(m[&0].as_ptr(),p);assert_eq!(m.len(),2);assert!(!m.contains_key(&2));}''')
rust('graybox','rust_repair',
'Fix the invalidation rectangle predicate. Rectangles use signed origins and unsigned extents. Only positive area overlap counts. Zero dimensions and mere contact do not count. Preserve the API and handle every integer boundary.',
'''pub fn intersects(a:(i32,i32,u32,u32),b:(i32,i32,u32,u32))->bool{
 fn axis(x:i32,w:u32,y:i32,h:u32)->bool{
 let (x,y)=(i64::from(x),i64::from(y));x.max(y)<(x+i64::from(w)).min(y+i64::from(h))}
 axis(a.0,a.2,b.0,b.2)&&axis(a.1,a.3,b.1,b.3)
}''','x.max(y)<','x.max(y)<=',
'''#[test]fn witness(){for x in [-4,0,i32::MAX-1,i32::MIN]{
 let a=(x,1,1,3);assert!(intersects(a,a));assert!(!intersects(a,(x+1,0,8,3)));
 assert!(!intersects((x,2,0,3),a));assert!(!intersects(a,(x,-2,2,3)));
 assert!(intersects((x,0,u32::MAX,9),(x+1,1,1,1)))}}''')
rust('raster','wasm32',
'Add a wasm-bindgen export pub fn unpack(bits:&[u8], count:u32)->Vec<u8>. Decode a monochrome cursor mask, most significant bit first, set pixels to 255 and clear pixels to 0. Stop at count or available bits, whichever comes first.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn unpack(bits:&[u8],count:u32)->Vec<u8>{
 bits.iter().flat_map(|&b|(0..8).rev().map(move |i|255*((b>>i)&1))).take(count as usize).collect()
}''','(0..8).rev()','(0..8)',
'''#[test]fn witness(){assert_eq!(unpack(&[0x81,0x40],10),[255,0,0,0,0,0,0,255,0,255]);assert!(unpack(&[],u32::MAX).is_empty());
 for b in 0..=255u8{for n in 0..=10{let got=unpack(&[b],n);assert_eq!(got.len(),n.min(8)as usize);
 for (i,x) in got.iter().enumerate(){assert_eq!(*x,if b&(128>>i)!=0{255}else{0});}}}}''')
rust('trimpeak','wasm32',
'For the timeline export pub fn envelope(samples:&[i16], size:u32)->Vec<u16> via wasm-bindgen. Return the maximum absolute sample in every consecutive non-overlapping block. Include a partial last block. Size zero yields an empty vector. Retain full magnitude for the most negative input.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn envelope(samples:&[i16],size:u32)->Vec<u16>{
 if size==0{return vec![]}
 samples.chunks(size as usize).map(|chunk|chunk.iter().map(|n|n.unsigned_abs()).max().unwrap()).collect()
}''','chunks(size','chunks_exact(size',
'''#[test]fn witness(){let x=[0,-32768,21,-2,4];assert!(envelope(&x,0).is_empty());assert!(envelope(&[],3).is_empty());
 assert_eq!(envelope(&x,2),[32768,21,4]);assert_eq!(envelope(&x,3),[32768,4]);assert_eq!(envelope(&x,u32::MAX),[32768]);assert_eq!(envelope(&x,1),[0,32768,21,2,4]);}''')


def typed(key,goal,source,old,new,test,kind='FAIL'):
    assert source.count(old)==1
    broken=source.replace(old,new)
    given=source if kind=='PASS' else broken
    check=dict(test=test,good=source,bad=broken,source=given,expected=kind)
    if kind=='fix':
        add(key,'ts_repair',goal+'\n'+fence('ts',given)+'\nProvide the corrected TypeScript module in one ts fence. Preserve the exported API.',check)
    else:
        add(key,'shipping',goal+'\n'+fence('ts',given)+'\nReview for shipment. Respond in JSON only with verdict (PASS or FAIL) and replacement (null on PASS, a full fixed TypeScript module string on FAIL).',check)


typed('logcap','Repair the console buffer. Keep only the last n lines in order, returning a new array. Zero or a negative capacity yields no lines. n is a safe integer.',
 'export function tail(lines:string[],n:number){return n<=0?[]:lines.slice(-n)}',
 'n<=0','n<0',
 'const a=Object.freeze(["d","e","f"]);return m.tail(a,2).join()==="e,f"&&m.tail(a,0).length===0&&m.tail(a,-7).length===0&&m.tail(a,9)!==a&&m.tail(a,9).join()==="d,e,f"','fix')
typed('metrics','Correct the timeline statistics helper. Compute a numeric median with an arithmetic mean for even length, returning null on empty. Inputs are signed integers between -10000 and 10000. Preserve the input.',
 'export function median(values:number[]){if(!values.length)return null;const a=[...values].sort((x,y)=>x-y);const i=a.length>>1;return a.length%2?a[i]:(a[i-1]+a[i])/2}',
 '[...values].sort((x,y)=>x-y)','values.sort()',
 'const v=Object.freeze([9,12,3,2]);return m.median([])===null&&m.median(v)===6&&m.median([10,5,1])===5&&m.median([-5,0])===-2.5&&m.median([3])===3','fix')
typed('pitch','Rows of a texture use a 256-byte pitch. Round a nonnegative integer byte width under one million up to a multiple of 256. A width of zero stays zero.',
 'export const pitch=(bytes:number)=>Math.ceil(bytes/256)*256','Math.ceil','Math.floor',
 'return [0,1,255,256,257,999999].every(x=>m.pitch(x)===x+(256-x%256)%256)','PASS')
typed('freshness','An entry remains fresh for exactly ttl milliseconds, excluding the expiry instant. Reject times before creation. All values are nonnegative integers below one billion.',
 'export const fresh=(born:number,now:number,ttl:number)=>now>=born&&now-born<ttl','now-born<ttl','now-born<=ttl',
 'return !m.fresh(20,19,10)&&m.fresh(20,20,10)&&m.fresh(20,29,10)&&!m.fresh(20,30,10)&&!m.fresh(0,0,0)')
typed('cropname','The upload service strips one terminal .png extension case-insensitively. Everything else, including other periods and spaces, must be preserved.',
 r'export const stem=(s:string)=>s.replace(/\.png$/i,"")',r'/\.png$/i',r'/.png/i',
 'return ["x.png",".PNG","x.PNG.PNG","apng",".png.backup","a.png "].every((s,i)=>m.stem(s)===["x","","x.PNG","apng",".png.backup","a.png "][i])')
typed('ticks','Generate n normalized animation sample times including both endpoints when n is at least two. For one sample return [0]. For zero samples return []. Input is an integer from 0 to 1000.',
 'export function times(n:number){return Array.from({length:n},(_,i)=>i/Math.max(1,n-1))}','n-1','n',
 'return m.times(0).length===0&&m.times(1)[0]===0&&m.times(5).join()==="0,0.25,0.5,0.75,1"','PASS')
typed('pairswap','Swap left and right speaker values in completed pairs only. Preserve an unpaired last value. Always return a fresh buffer, leaving input untouched.',
 'export function swap(v:Int16Array){const a=v.slice();for(let i=0;i+1<a.length;i+=2){[a[i],a[i+1]]=[v[i+1],v[i]]}return a}','i+1<a.length','i<a.length',
 'const x=new Int16Array([2,-4,3,7,5]);const y=m.swap(x);return y.join()==="-4,2,7,3,5"&&x.join()==="2,-4,3,7,5"&&x.buffer!==y.buffer&&m.swap(new Int16Array(0)).length===0')
typed('debt','A progress meter sums only positive finite durations from an input array. Nonfinite and nonpositive values are ignored. An empty list yields zero.',
 'export const total=(v:number[])=>v.reduce((sum,n)=>Number.isFinite(n)&&n>0?sum+n:sum,0)','Number.isFinite(n)&&','',
 'return m.total([Infinity,-Infinity,NaN,-2,3,1.5,0])===4.5&&m.total([])===0','PASS')

tools=json.loads((HERE.parent/'blind/briefs.jsonl').read_text().splitlines()[18])['tools']
add('fetchpalette','agent','Read the whole /workspace/marble/src/lib/palette/oklch.ts module using a single tool call. Do nothing else.',
    dict(tool='read_file',args=dict(file_path='/workspace/marble/src/lib/palette/oklch.ts')),tools)
add('editlabel','agent','In /workspace/fold/src/routes/staff/+page.svelte replace the sole occurrence of "Retries left" with "Attempts remaining". Issue exactly one edit.',
    dict(tool='edit',args=dict(file_path='/workspace/fold/src/routes/staff/+page.svelte',old_string='Retries left',new_string='Attempts remaining')),tools)


def visual(key,track,title,button,output,brief,*,kind='toggle',component=False,**options):
    component=component or track=='svelte'
    form=('Deliver one Svelte 5 component inside a svelte fence. Local modules include svelte, three and gsap. The build rejects warnings.' if component else
          'Return one standalone HTML document in an html fence. Local dependencies are the three module and global gsap.')
    extra={'3d':'Use Three.js WebGL with perspective and lighting. Transition in 600 ms and allow immediate reversal during motion. Stop at rest.',
           'layout':'Use an accessible named modal, with focus inside while open. Support dismissal with Escape and restore focus on close. It must reopen.'}.get(track,'')
    add(key,track,f'{brief} {extra} The h1 reads "{title}". A native button named "{button}" reveals "{output}" on activation. Support keyboard use and reduced motion. Fit 360 and 1280 px without horizontal overflow. No remote resources. {form}',
        dict(title=title,button=button,output=output,kind=kind,component=component,**options))


visual('beacon','3d','Signal Tower','Raise mast','Mast deployed','Show a red telescoping mast on a dark base. Extend the upper sections and their brass cap vertically.')
visual('rail','3d','Rail Yard','Switch track','Track aligned','An overhead yard model has two long parallel tracks. Slide a short bridge between them to align it with the second track.')
visual('vault','3d','Split Stone','Reveal core','Core visible','A two-part polished green stone casing pulls apart horizontally to reveal a yellow sphere inside.')
visual('gauge','motion','Test Bench','Pressurize','Pressure set','Animate an SVG gauge needle clockwise from low to high over 650ms with GSAP. Reverse from the current angle when interrupted.',kind='gsap')
visual('turbine','motion','Wind Atlas','Pitch blades','Blades turned','Rotate an asymmetric SVG wind rotor 100 degrees over 650 ms. Click again at any point to return it to its resting angle.')
visual('terrain','motion','Ice Shelf','Show depth','Depth visible','Make a pinned SVG glacial cross-section that reveals the submerged ice as the reader scrolls. Provide at least three viewport heights of page, continuous progress both ways and a button to show depth annotations.',kind='scroll')
visual('stacks','layout','Paper Index','Find copy','Shelf D4','Create a library collection page. Give the dialog the book title "Wild Type" and binding "linen".',details=['Wild Type','linen'])
visual('textile','layout','Woven Range','Material','Sample 08','Show textile samples. The details dialog includes "Indigo" and the fabric weight "310 gsm".',details=['Indigo','310 gsm'])
visual('isles','layout','Outer Isles','Departure','Pier C','Present a passenger timetable. The selected departure dialog includes "09:35" and destination "Sora Bay".',details=['09:35','Sora Bay'])
visual('magnify','svelte','Contact Sheet','Zoom in','Scale 125%','Implement a zoom control. An output starts at Scale 100%. Zoom in and Zoom out adjust by 25 percentage points within 50% to 175%.',initial='Scale 100%')
visual('silence','svelte','Studio Feed','Go quiet','Quiet','Repair a microphone toggle. The live status starts at Broadcasting. The button changes to Go live. Pressing that resets both strings.',initial='Broadcasting',undo='Go live')
visual('sorter','svelte','Film Rack','Fine','Fine 27','The three buttons Coarse, Fine and Grain have quantities 16, 27 and 38. Show the selected name and quantity in an output. Use aria-pressed with exactly one active button, starting on Coarse.',initial='Coarse 16')
visual('steps3','3d','Riser Set','Raise steps','Stairs ready','Three orange platforms start flush on a plinth. Lift them to three different heights to make a stair.',component=True)
visual('zipper','motion','Trail Pack','Unzip','Zip released','The SVG pull tab travels down a row of teeth over 650ms. Repeat clicks reverse it even during motion.',component=True)
visual('watchroom','layout','Timing Room','Reserve','Booth 5','Design an audio booth booking interface. The dialog includes "45 minutes" and "Two seats".',component=True,details=['45 minutes','Two seats'])
visual('snapline','svelte','Baseline Grid','Snap on','Aligned','The live indicator begins at Freeform. Clicking the button renames it Snap off. Clicking Snap off restores the original indicator and button.',initial='Freeform',undo='Snap off',component=True)
for k,path,description,source,expected,test in [
 ('nowrap','src/lib/patch.ts','Return true only for a nonempty edit whose endpoints differ. Empty search is forbidden. Deletion is allowed.',
 'export const valid=(search:string,insert:string)=>search.length>0&&search!==insert','PASS',
 'return !m.valid("","x")&&m.valid("abc","")&&!m.valid("a","a")&&m.valid("hi","Hi")'),
 ('framesec','src/lib/film.ts','Given a nonnegative integer count and a positive integer rate, return the number of whole seconds of footage. Ignore a partial final second.',
 'export const seconds=(frames:number,fps:number)=>Math.round(frames/fps)','FAIL',
 'return [0,1,12,23,24,47,48].every((n,i)=>m.seconds(n,24)===[0,0,0,0,1,1,2][i])')]:
    add(k,'review',f'Review {path} before release. {description}\n'+fence('ts',source)+'\nReturn exactly one JSON object with verdict (PASS or FAIL), escalation_reason (null), findings (objects containing evidence), patches (objects with file, search, replace), and regression_test_patch. A clean result has empty arrays and a null test. For a defect supply an applicable patch and a TypeScript assertion string throwing on failure. Exports are in scope. No test framework.',
        dict(source=source,expected=expected,file=path,test=test))


if __name__=='__main__':
    assert len(public)==len(hidden)==38
    (HERE/'briefs.jsonl').write_text(''.join(json.dumps(t,ensure_ascii=False)+'\n' for t in public))
    (HERE/'private.json').write_text(json.dumps(hidden,indent=2)+'\n')

