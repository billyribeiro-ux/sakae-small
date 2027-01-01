"""Round six. Only the public file is sent to inference. Oracle code is used by the verifier."""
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



rust('tilebytes','rust_build',
'Implement pub fn texture_bytes(w:u32,h:u32,align:u32)->Option<u64> for a WebGPU upload. Each RGBA row is padded up to a multiple of align bytes. Require nonzero dimensions and a nonzero power-of-two alignment. Return None on overflow.',
'''pub fn texture_bytes(w:u32,h:u32,align:u32)->Option<u64>{
 if w==0||h==0||!align.is_power_of_two(){return None}
 let a=u64::from(align);
 (u64::from(w)*4).div_ceil(a).checked_mul(a)?.checked_mul(u64::from(h))
}''','!align.is_power_of_two()','align==0',
'''#[test]fn witness(){
 for (w,h,a,x) in [(1,2,256,Some(512)),(4,1,8,Some(16)),(0,2,8,None),(2,0,4,None),(2,1,3,None),(1,1,0,None),(u32::MAX,1,1,Some(17179869180)),(u32::MAX,u32::MAX,4,None)]{
 assert_eq!(texture_bytes(w,h,a),x)}
}''')

rust('queueframes','rust_build',
'Design pub fn push_frame(q:&mut std::collections::VecDeque<String>, next:String, cap:usize)->Vec<String>. Append next, then evict and return all surplus frames oldest first. The new limit may shrink to zero. Move strings without cloning their contents.',
'''pub fn push_frame(q:&mut std::collections::VecDeque<String>,next:String,cap:usize)->Vec<String>{
 q.push_back(next);
 q.drain(..q.len().saturating_sub(cap)).collect()
}''','saturating_sub(cap)','saturating_sub(cap.max(1))',
'''#[test]fn witness(){
 let mut q=std::collections::VecDeque::from([String::from("A"),"B".into(),"C".into()]);
 let ptr=q[0].as_ptr(); let e=push_frame(&mut q,"D".into(),2); assert_eq!(e,["A","B"]);assert_eq!(e[0].as_ptr(),ptr);
 assert_eq!(push_frame(&mut q,"E".into(),0),["C","D","E"]);assert!(q.is_empty());
 assert!(push_frame(&mut q,"F".into(),usize::MAX).is_empty());assert_eq!(q[0],"F");
}''')

rust('flight','rust_build',
'Provide pub async fn latest(rx:&mut tokio::sync::watch::Receiver<u64>)->Option<u64>. Return the next unseen render version and mark the newest value seen. The initial version is already seen. After the sender closes, an unseen last change is delivered once before None. Do not block an executor thread.',
'''pub async fn latest(rx:&mut tokio::sync::watch::Receiver<u64>)->Option<u64>{
 rx.changed().await.ok()?;
 Some(*rx.borrow_and_update())
}''','rx.changed().await.ok()?;','if rx.has_changed().is_err(){return None} rx.changed().await.ok()?;',
'''#[tokio::test]async fn witness(){
 let (tx,mut rx)=tokio::sync::watch::channel(3u64);
 assert!(tokio::time::timeout(std::time::Duration::from_millis(12),latest(&mut rx)).await.is_err());
 tx.send(8).unwrap();tx.send(9).unwrap();assert_eq!(latest(&mut rx).await,Some(9));
 tx.send(12).unwrap();drop(tx);assert_eq!(latest(&mut rx).await,Some(12));assert_eq!(latest(&mut rx).await,None);
}''')

rust('foldclip','rust_build',
'Write pub fn clip_span(start:i64,end:i64,limit:i64)->Option<std::ops::Range<i64>>. Clip a half-open time interval against [0, limit). Empty, backwards and disjoint intervals have no result. Handle extreme timestamps exactly.',
'''pub fn clip_span(start:i64,end:i64,limit:i64)->Option<std::ops::Range<i64>>{
 let lo=start.max(0);let hi=end.min(limit);(lo<hi).then_some(lo..hi)
}''','lo<hi','lo<=hi',
'''#[test]fn witness(){
 for s in [i64::MIN,-2,0,2,3,i64::MAX]{for e in [-3,0,2,6,i64::MAX]{for t in [-1,0,4,i64::MAX]{
 let r=s.max(0)..e.min(t);assert_eq!(clip_span(s,e,t),if r.is_empty(){None}else{Some(r)});
 }}}
}''')

rust('thumbs','rust_repair',
'Fix the thumbnail cache. Concurrent calls must atomically insert 1 on a miss, otherwise increment the existing hit count without wrapping at u64::MAX. Return the updated count. Avoid a guard deadlock.',
'''pub fn hit(m:&dashmap::DashMap<String,u64>,key:String)->u64{
 let mut count=m.entry(key).or_insert(0);
 *count=count.saturating_add(1);
 *count
}''','saturating_add','wrapping_add',
'''#[test]fn witness(){
 let m=dashmap::DashMap::new();
 assert_eq!(hit(&m,"p".into()),1);
 std::thread::scope(|scope|{for _ in 0..6{scope.spawn(||{for _ in 0..100{hit(&m,"p".into());}});}});
 assert_eq!(*m.get("p").unwrap(),601);
 m.insert("x".into(),u64::MAX);assert_eq!(hit(&m,"x".into()),u64::MAX);assert_eq!(*m.get("x").unwrap(),u64::MAX);
}''')

rust('readchunk','rust_repair',
'Repair this length-prefixed frame parser. Read an unsigned 16-bit big-endian byte count followed by exactly that many bytes. Borrow the payload and advance the slice past it only when complete. A zero-length frame is valid.',
'''pub fn frame<'a>(input:&mut &'a [u8])->Option<&'a [u8]>{
 let (header,data)=input.split_at_checked(2)?;
 let size=u16::from_be_bytes([header[0],header[1]]) as usize;
 let (out,tail)=data.split_at_checked(size)?;
 *input=tail;
 Some(out)
}''','let (out,tail)=','*input=data;let (out,tail)=',
'''#[test]fn witness(){
 for b in [&[0u8][..],&[0,2,8],&[1,0,9,8]]{let mut p=b;assert_eq!(frame(&mut p),None);assert_eq!(p,b);}
 let a=[0,0,0,2,3,7,9];let mut p=&a[..];
 assert_eq!(frame(&mut p),Some(&[][..]));let f=frame(&mut p).unwrap();assert_eq!(f,&[3,7]);assert_eq!(f.as_ptr(),a[4..].as_ptr());assert_eq!(p,&[9]);
}''')

rust('lane','rust_repair',
'Fix a nonblocking thumbnail admission helper. Return one owned Tokio permit if available and a static error "closed" or "full" otherwise. The caller must keep its Arc. Dropping the returned permit restores capacity.',
'''pub fn enter(pool:&std::sync::Arc<tokio::sync::Semaphore>)->Result<tokio::sync::OwnedSemaphorePermit,&'static str>{
 use tokio::sync::TryAcquireError;
 pool.clone().try_acquire_owned().map_err(|e|match e{TryAcquireError::Closed=>"closed",TryAcquireError::NoPermits=>"full"})
}''','Closed=>"closed"','Closed=>"full"',
'''#[test]fn witness(){
 let pool=std::sync::Arc::new(tokio::sync::Semaphore::new(1));
 let ticket=enter(&pool).unwrap();assert_eq!(enter(&pool).err(),Some("full"));
 drop(ticket);assert_eq!(pool.available_permits(),1);pool.close();assert_eq!(enter(&pool).err(),Some("closed"));
}''')

rust('handles','rust_repair',
'Correct this suffix splitter for virtual asset identifiers. Use only the last ASCII # as the delimiter. Require nonempty sides, preserve earlier delimiters and return borrowed slices without trimming Unicode text.',
'''pub fn split_asset(s:&str)->Option<(&str,&str)>{
 let (base,fragment)=s.rsplit_once('#')?;
 (!base.is_empty()&&!fragment.is_empty()).then_some((base,fragment))
}''','rsplit_once','split_once',
'''#[test]fn witness(){
 for x in ["#end","x#","#","a","＃"]{assert!(split_asset(x).is_none())}
 let a="夜#a# β";let (x,y)=split_asset(a).unwrap();assert_eq!((x,y),("夜#a"," β"));assert_eq!(x.as_ptr(),a.as_ptr());
}''')

rust('unpackmask','wasm32',
'At the WebAssembly boundary expose pub fn expand(bits:&[u8], count:u32)->Vec<u8> via wasm-bindgen. Emit the first count bits in most significant first order with 255 for set and 0 for clear. If count exceeds available bits, return empty without attempting a large allocation.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn expand(bits:&[u8],count:u32)->Vec<u8>{
 let n=count as usize;
 if n.div_ceil(8)>bits.len(){return vec![]}
 (0..n).map(|i|if bits[i/8] & (128>>(i%8))!=0{255}else{0}).collect()
}''','128>>(i%8)','1<<(i%8)',
'''#[test]fn witness(){
 assert!(expand(&[255],u32::MAX).is_empty());assert!(expand(&[1],0).is_empty());
 assert_eq!(expand(&[0b10100011,0x80],10),[255,0,255,0,0,0,255,255,255,0]);
 for x in 0..=255u8{let mask=expand(&[x],8);assert_eq!(mask.len(),8);assert_eq!(mask.iter().enumerate().fold(0,|acc,(i,&v)|acc|((v/255)<<(7-i))),x)}
}''')

rust('polarity','wasm32',
'For a waveform renderer, expose pub fn zero_crossings(signal:&[i16])->Vec<u32> with wasm-bindgen. Return indices where a nonzero sample changes sign relative to the preceding nonzero sample. Ignore runs of zero and count neither the first sample nor silence as a crossing.',
'''use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn zero_crossings(signal:&[i16])->Vec<u32>{
 let mut prior=0;let mut v=Vec::new();
 for (i,&sample) in signal.iter().enumerate(){if sample==0{continue}
 let now=sample.signum();if prior!=0&&now!=prior{v.push(i as u32)}prior=now;}
 v
}''','prior!=0&&','',
'''#[test]fn witness(){
 assert!(zero_crossings(&[]).is_empty());assert!(zero_crossings(&[0,1,0,1,0]).is_empty());
 assert_eq!(zero_crossings(&[0,-3,0,0,2,i16::MIN,i16::MAX,0,-4,-1]),[4,5,6,8]);
}''')

def typed(key,goal,source,old,new,test,kind='FAIL'):
    assert source.count(old)==1
    broken=source.replace(old,new)
    given=source if kind=='PASS' else broken
    check=dict(test=test,good=source,bad=broken,source=given,expected=kind)
    if kind=='fix':
        add(key,'ts_repair',goal+'\n'+fence('ts',given)+'\nProvide the corrected TypeScript module in one ts fence. Preserve the exported API.',check)
    else:
        add(key,'shipping',goal+'\n'+fence('ts',given)+'\nReview for shipment. Respond in JSON only with verdict (PASS or FAIL) and replacement (null on PASS, a full fixed TypeScript module string on FAIL).',check)



typed('dragid','Repair active drag identity. A null current pointer adopts the incoming number. An existing pointer, including ID zero, must not be overwritten.',
 'export function latch(active:number|null,id:number){return active??id}','??','||',
 'return m.latch(null,4)===4&&m.latch(0,91)===0&&m.latch(81,0)===81','fix')

typed('pinvalue','Repair keyframe insertion. Given ascending distinct nonnegative finite timestamps and a new finite time, return a fresh sorted array without duplicate timestamps. Do not sort the original in place.',
 'export function addKey(times:readonly number[],t:number){return [...new Set([...times,t])].sort((x,y)=>x-y)}',
 '((x,y)=>x-y)','()',
 'const v=Object.freeze([0,2,11]);return m.addKey(v,11).join()==="0,2,11"&&m.addKey(v,10).join()==="0,2,10,11"&&m.addKey(v,2)!==v&&m.addKey([],3)[0]===3','fix')

typed('ratiobox','Fit an image in a bounding rectangle without cropping or upscaling. Width and height arguments are positive. Return the uniform scale.',
 'export const fit=(w:number,h:number,bw:number,bh:number)=>Math.min(1,bw/w,bh/h)','1,bw/w','bw/w',
 'return m.fit(3,3,9,8)===1&&m.fit(8,4,4,4)===.5&&m.fit(2,10,9,1)===.1')

typed('buckets','A scrubber maps normalized finite progress to an integer bucket in [0,n-1]. Out of range input clamps, boundaries belong to the higher bucket. n is a positive integer.',
 'export const bucket=(p:number,n:number)=>Math.max(0,Math.min(n-1,Math.floor(p*n)))','Math.floor','Math.round',
 'return [-.02,0,.249,.25,.76,1,1.5].every((p,i)=>m.bucket(p,4)===[0,0,0,1,3,3,3][i])&&m.bucket(1,1)===0','PASS')

typed('equalrgb','A palette compare operation ignores alpha only. Compare exactly three channels of each four-element RGBA tuple.',
 'export const same=(a:number[],b:number[])=>a.slice(0,3).every((x,i)=>x===b[i])','0,3','0,4',
 'return m.same([4,5,6,0],[4,5,6,255])&&[0,1,2].every(i=>{const a=[4,5,6,0];a[i]++;return !m.same(a,[4,5,6,0])})')

typed('repaint','A dirty rectangle is visible when its width and height are both strictly positive and finite.',
 'export const visible=(w:number,h:number)=>Number.isFinite(w)&&Number.isFinite(h)&&w>0&&h>0','w>0&&h>0','w*h>0',
 'return m.visible(.5,2)&&!m.visible(-1,-2)&&!m.visible(0,2)&&!m.visible(2,Infinity)&&!m.visible(NaN,3)','PASS')

typed('baseline','A snapping helper rounds to the nearest multiple of a strictly positive grid spacing, using Math.round to resolve ties. Inputs are finite.',
 'export const snap=(x:number,step:number)=>Math.round(x/step)*step','x/step','x*step',
 'return m.snap(3,2)===4&&m.snap(-3,2)===-2&&m.snap(8.8,.5)===9&&m.snap(.1,4)===0','PASS')

typed('solo','An immutable solo setting toggles the selected layer. Activating the same layer clears selection. An empty string is a valid layer ID.',
 'export function solo(old:string|null,next:string){return old===next?null:next}','old===next','old&&old===next',
 'return m.solo(null,"")===""&&m.solo("","")===null&&m.solo("a","a")===null&&m.solo("b","a")==="a"')

tools=json.loads((HERE.parent/'blind/briefs.jsonl').read_text().splitlines()[18])['tools']
add('readcamera','agent','Retrieve the complete source of /workspace/field/src/lib/gl/camera.ts. Only one action, no commentary.',
    dict(tool='read_file',args=dict(file_path='/workspace/field/src/lib/gl/camera.ts')),tools)
add('edittooltip','agent','Apply one exact edit to /workspace/editor/src/lib/Export.svelte. Change the unique text Download still to Save frame. Do not alter the filename or any other content.',
    dict(tool='edit',args=dict(file_path='/workspace/editor/src/lib/Export.svelte',old_string='Download still',new_string='Save frame')),tools)

def visual(key,track,title,button,output,brief,*,kind='toggle',component=False,**options):
    component=component or track=='svelte'
    form=('Deliver one Svelte 5 component inside a svelte fence. Local modules include svelte, three and gsap. The build rejects warnings.' if component else
          'Return one standalone HTML document in an html fence. Local dependencies are the three module and global gsap.')
    extra={'3d':'Use Three.js WebGL with perspective and lighting. Transition in 600 ms and allow immediate reversal during motion. Stop at rest.',
           'layout':'Use an accessible named modal, with focus inside while open. Support dismissal with Escape and restore focus on close. It must reopen.'}.get(track,'')
    add(key,track,f'{brief} {extra} The h1 reads "{title}". A native button named "{button}" reveals "{output}" on activation. Support keyboard use and reduced motion. Fit 360 and 1280 px without horizontal overflow. No remote resources. {form}',
        dict(title=title,button=button,output=output,kind=kind,component=component,**options))



visual('cargo','3d','Loading Bay','Load crate','Crate aboard','Place a blue container on a dock next to a barge. Transfer it onto the deck across the gap.')
visual('scope','3d','Star Finder','Deploy tube','Tube extended','Build a brass telescope with a dark blue objective and a silver sliding section on a stand. Extend the barrel along its optical axis.')
visual('pages','3d','Open Folio','Turn cover','Cover open','Create a hardback album with an ivory page block, a red cover and a dark binding. Rotate the cover around its hinge so the page block is visible.')
visual('plunger','motion','Print Works','Lower platen','Ink pressed','Show an SVG press platen descending vertically towards a stationary sheet. Use a reversible 650 ms GSAP tween, including fast repeated taps.',kind='gsap')
visual('radar','motion','Harbor Radar','Sweep sector','Sector scanned','Sweep an inline SVG wedge around a central pivot from north through 140 degrees over 650 ms. Reverse on reactivation without restarting.')
visual('shaft','motion','Descent','Show markers','Markers visible','Pin an SVG diagram of a mine lift. Move the lift down a shaft with continuous native scroll progress over at least three viewport heights. Scrolling back reverses movement. The button toggles depth annotations.',kind='scroll')
visual('clayroom','layout','Kiln Notes','Check firing','Batch C7','Build a ceramics workshop schedule. Put “Stoneware” and “1260 °C” in the firing details dialog.',details=['Stoneware','1260 °C'])
visual('hangar','layout','Air Mail','Track parcel','Transfer complete','Design a tracking page for a courier. The parcel dialog needs “Gate 12” and “Reykjavik”.',details=['Gate 12','Reykjavik'])
visual('plum','layout','Orchard','View harvest','Row 16','Create a fruit grower profile with a picking calendar dialog. Show “Damson” and “September” inside it.',details=['Damson','September'])
visual('onion','svelte','Onion Skin','More frames','Frames 4','Repair a preview depth stepper. Show Frames 3 in an output initially. More frames and Fewer frames change the count by one, clamped between 1 and 5.',initial='Frames 3')
visual('freeze','svelte','Timeline','Hold frame','Paused','Show a live status Playing initially. Once held, the button becomes Resume. Resume restores Playing and the original button.',initial='Playing',undo='Resume')
visual('spacing','svelte','Type Lab','Wide','Wide 18','Build a single-choice letter spacing control. Use three buttons Tight, Book and Wide corresponding to 2, 9 and 18. Initially Book is selected. Exactly one aria-pressed is true. Show the selected name, one space, then its value in an output.',initial='Book 9')
visual('glasshouse','3d','Greenhouse','Slide door','Door parked','Build a pale framed greenhouse with two green side walls and a yellow sliding entrance. Move the sliding panel sideways until the opening is clear.',component=True)
visual('sliderule','motion','Slide Rule','Measure','Mark reached','Move a translucent SVG cursor from the first graduation of a ruler to the final one. Use 650ms of motion with immediate reversal on another press.',component=True)
visual('tailor','layout','Fitting Room','Choose time','Appointment','Create a tailoring studio page. The appointment dialog should show “Room 3” and “11:20”.',component=True,details=['Room 3','11:20'])
visual('filltool','svelte','Paint Bucket','Enable fill','Fill active','Repair a tool switch. Show an initial live status Stroke only. The activated button reads Disable fill and clicking that restores the initial button and status.',initial='Stroke only',undo='Disable fill')

for k,path,description,source,expected,test in [
 ('mscheck','src/lib/timing.ts','Return elapsed duration in milliseconds for finite start and end values. Clamp reversed intervals to zero.',
 'export const elapsed=(start:number,end:number)=>Math.max(0,end-start)','PASS',
 'return m.elapsed(1,7)===6&&m.elapsed(8,1)===0&&m.elapsed(7,7)===0'),
 ('bands','src/lib/channel.ts','Map a zero-based interleaved sample index to its channel number. Inputs are safe nonnegative integers and channels is positive.',
 'export const channel=(i:number,channels:number)=>Math.floor(i/channels)','FAIL',
 'return [0,1,2,3,4,5,6].every(n=>m.channel(n,3)===[0,1,2,0,1,2,0][n])')]:

    add(k,'review',f'Review {path} before release. {description}\n'+fence('ts',source)+'\nReturn exactly one JSON object with verdict (PASS or FAIL), escalation_reason (null), findings (objects containing evidence), patches (objects with file, search, replace), and regression_test_patch. A clean result has empty arrays and a null test. For a defect supply an applicable patch and a TypeScript assertion string throwing on failure. Exports are in scope. No test framework.',
        dict(source=source,expected=expected,file=path,test=test))


if __name__=='__main__':
    assert len(public)==len(hidden)==38
    (HERE/'briefs.jsonl').write_text(''.join(json.dumps(t,ensure_ascii=False)+'\n' for t in public))
    (HERE/'private.json').write_text(json.dumps(hidden,indent=2)+'\n')

