"""Stand-alone release engineering lessons. Evaluate the same way as generated Rust libraries."""
from experiment import *
from checks import previous
from tempfile import TemporaryDirectory

# Prompt, implementation, broken span, replacement, private check.
UNITS = {
'lease':(
    'In a Rust asset server implement take_slot(&AtomicUsize, limit: usize) -> Option<Slot> with a borrowed RAII guard. Enforce the cap across threads, never overflow, and release exactly one slot on drop including unwinding. The counter is only an occupancy count.',
    '''use std::sync::atomic::{AtomicUsize, Ordering};

#[must_use]
pub struct Slot<'a>(&'a AtomicUsize);

pub fn take_slot(used: &AtomicUsize, limit: usize) -> Option<Slot<'_>> {
    // Lazy evaluation avoids incrementing usize::MAX even in debug builds.
    used.try_update(Ordering::Relaxed, Ordering::Relaxed, |n| {
        (n < limit).then(|| n + 1)
    }).ok().map(|_| Slot(used))
}

impl Drop for Slot<'_> {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::Relaxed);
    }
}''','n < limit','n <= limit',
    '''#[test] fn witness(){
        let used=AtomicUsize::new(0);
        assert!(take_slot(&used,0).is_none());
        let hold=take_slot(&used,1).unwrap();
        std::thread::scope(|s|{for _ in 0..12{s.spawn(||assert!(take_slot(&used,1).is_none()));}});
        drop(hold);
        let _=std::panic::catch_unwind(||{let _s=take_slot(&used,1).unwrap();panic!("exit")});
        assert_eq!(used.load(Ordering::Relaxed),0);
        let full=AtomicUsize::new(usize::MAX);assert!(take_slot(&full,usize::MAX).is_none());
    }'''),
'merge_stream':(
    'Build render_batches(input: tokio::sync::mpsc::Receiver<u32>, out: tokio::sync::mpsc::Sender<Vec<u32>>, width: NonZeroUsize) as an async function. Send jobs in arrival order in fixed-width batches. Flush a partial tail at EOF. Stop promptly even on idle input when output closes. Hold at most one batch locally.',
    '''use std::{mem, num::NonZeroUsize};
use tokio::sync::mpsc::{Receiver, Sender};

pub async fn render_batches(mut input: Receiver<u32>, out: Sender<Vec<u32>>, width: NonZeroUsize) {
    let mut batch = Vec::new();
    loop {
        let item = tokio::select! {
            biased;
            _ = out.closed() => return,
            x = input.recv() => x,
        };
        match item {
            Some(job) => batch.push(job),
            None => {
                if !batch.is_empty() { let _ = out.send(batch).await; }
                return;
            }
        }
        if batch.len() == width.get() && out.send(mem::take(&mut batch)).await.is_err() {
            return;
        }
    }
}''','if !batch.is_empty()','if batch.is_empty()',
    '''#[tokio::test] async fn witness(){
        use tokio::{sync::mpsc::channel,time::{timeout,Duration}};
        let (a,b)=channel(4);let (c,mut d)=channel(1);
        let h=tokio::spawn(render_batches(b,c,NonZeroUsize::new(2).unwrap()));
        for i in [3,1,4]{a.send(i).await.unwrap()}drop(a);
        assert_eq!(d.recv().await,Some(vec![3,1]));assert_eq!(d.recv().await,Some(vec![4]));
        h.await.unwrap();assert_eq!(d.recv().await,None);
        let (_a,b)=channel(1);let (c,d)=channel(1);drop(d);
        timeout(Duration::from_secs(1),render_batches(b,c,NonZeroUsize::new(3).unwrap())).await.unwrap();
    }'''),
'snapshot':(
    'Implement refresh<T,E>(&RwLock<Arc<T>>, build: impl FnOnce()->Result<T,E>) -> Result<Arc<T>,E>. Use the standard library. Run the fallible builder without any lock. Atomically replace a successful value, returning the old Arc. Recover a poisoned lock by replacing its contents and clearing poison. Preserve old readers.',
    '''use std::sync::{Arc, RwLock};

pub fn refresh<T, E>(cell: &RwLock<Arc<T>>, build: impl FnOnce() -> Result<T, E>) -> Result<Arc<T>, E> {
    let next = Arc::new(build()?);
    let mut guard = cell.write().unwrap_or_else(|poison| poison.into_inner());
    let previous = std::mem::replace(&mut *guard, next);
    cell.clear_poison();
    Ok(previous)
}''','cell.clear_poison();','',
    '''#[test]fn witness(){
        let x=RwLock::new(Arc::new(3));let old=x.read().unwrap().clone();
        assert_eq!(refresh(&x,||{assert!(x.try_write().is_ok());Err(7)}),Err(7));
        let _=std::panic::catch_unwind(||{let _g=x.write().unwrap();panic!("fault")});
        assert!(x.is_poisoned());
        let prev=refresh(&x,||Ok::<_,()>(8)).unwrap();
        assert!(Arc::ptr_eq(&prev,&old));assert_eq!(**x.read().unwrap(),8);
    }'''),
'cue_sheet':(
    'Write parse_cues(&str) -> Result<Vec<(u32,&str)>,usize>. Each nonblank trimmed line is a decimal millisecond timestamp, a colon, and a trimmed nonempty label which may also contain colons. Permit equal times but reject decreasing timestamps and non-ASCII digits. On the first malformed entry return its one-based physical line number. Borrow all labels.',
    '''pub fn parse_cues(text: &str) -> Result<Vec<(u32, &str)>, usize> {
    let mut cues = Vec::new();
    let mut last = 0;
    for (i, line) in text.lines().enumerate() {
        let row = line.trim();
        if row.is_empty() { continue; }
        let n = i + 1;
        let (raw, label) = row.split_once(':').ok_or(n)?;
        let label = label.trim();
        if !raw.bytes().all(|c| c.is_ascii_digit()) || label.is_empty() { return Err(n); }
        let time: u32 = raw.parse().map_err(|_| n)?;
        if time < last { return Err(n); }
        last = time;
        cues.push((time, label));
    }
    Ok(cues)
}''',"row.split_once(':')","row.rsplit_once(':')",
    r'''#[test]fn witness(){
        let text=" \r\n0: a:b \r\n0: 東京\n 7: 💎";
        let v=parse_cues(text).unwrap();
        assert_eq!(v,[(0,"a:b"),(0,"東京"),(7,"💎")]);assert_eq!(v[0].1.as_ptr(),text[text.find("a:b").unwrap()..].as_ptr());
        for s in ["+3:x","3: ","4294967296:x","٢:label","1x"]{assert_eq!(parse_cues(s),Err(1))}
        assert_eq!(parse_cues("2:a\n\n1:b"),Err(3));
    }'''),
'evict':(
    'Fix this stale texture eviction function. Keep the newest record per key while retaining original chronological order among survivors. IDs are string keys, payloads are owned bytes. Avoid cloning payloads.',
    '''use std::collections::HashSet;

pub fn evict(items: &mut Vec<(String, Vec<u8>)>) {
    let mut seen = HashSet::new();
    items.reverse();
    items.retain(|(id, _)| seen.insert(id.clone()));
    items.reverse();
}''','    items.reverse();\n    items.retain','    items.retain',
    '''#[test]fn witness(){
        let mut v:Vec<_>=["a","b","a","z","b"].into_iter().enumerate().map(|(i,s)|(s.to_owned(),vec![i as u8])).collect();
        let ptr=v[2].1.as_ptr();evict(&mut v);assert_eq!(v[0].1.as_ptr(),ptr);
        assert_eq!(v,[("a".into(),vec![2]),("z".into(),vec![3]),("b".into(),vec![4])]);
        evict(&mut v);assert_eq!(v[0].1,vec![2]);
    }'''),
'variation':(
    'Repair this editor history function so a failed edit has no effect on either vector, a successful edit snapshots the original and clears redo, and a successful no-op preserves both histories. The supplied operation may edit the draft before returning an error.',
    '''pub fn edit<E>(undo: &mut Vec<String>, redo: &mut Vec<String>, current: &mut String,
               apply: impl FnOnce(&mut String) -> Result<(), E>) -> Result<(), E> {
    let mut draft = current.clone();
    apply(&mut draft)?;
    if *current != draft {
        undo.push(std::mem::replace(current, draft));
        redo.clear();
    }
    Ok(())
}''','        redo.clear();\n    }','    }\n    redo.clear();',
    '''#[test]fn witness(){
        let (mut u,mut r,mut c)=(vec![],vec!["later".into()],String::from("now"));
        assert!(edit(&mut u,&mut r,&mut c,|v|{v.clear();Err(1)}).is_err());
        assert_eq!(c,"now");assert_eq!(r,["later"]);assert!(u.is_empty());
        edit(&mut u,&mut r,&mut c,|_|Ok::<_,()>(())).unwrap();assert_eq!(r,["later"]);assert!(u.is_empty());
        edit(&mut u,&mut r,&mut c,|v|{v.push('!');Ok::<_,()>(())}).unwrap();
        assert_eq!(u,["now"]);assert!(r.is_empty());assert_eq!(c,"now!");
    }'''),

'popover':(
    'Fix the hover picker for a diagram. Return the topmost rectangle containing (x,y) using left/top inclusive and right/bottom exclusive edges. Later rectangles are on top. Coordinates and sizes can reach u32::MAX. Empty rectangles do not hit.',
    '''pub fn pick(rects: &[(u32,u32,u32,u32)], x: u32, y: u32) -> Option<usize> {
    rects.iter().rposition(|&(left, top, width, height)| {
        x.checked_sub(left).is_some_and(|dx| dx < width)
            && y.checked_sub(top).is_some_and(|dy| dy < height)
    })
}''','dx < width','dx <= width',
    '''#[test]fn witness(){
        let v=[(1,1,2,3),(1,2,1,1),(2,2,0,1)];
        assert_eq!(pick(&v,1,2),Some(1));assert_eq!(pick(&v,2,2),Some(0));
        assert_eq!(pick(&v,3,2),None);assert_eq!(pick(&v,0,2),None);
        assert_eq!(pick(&[(u32::MAX,0,2,1)],u32::MAX,0),Some(0));
    }'''),
'flush':(
    'Fix a buffered export helper. A successful return means every byte was accepted and the writer was flushed. Preserve the underlying I/O error. Writers can perform partial writes or signal interruption.',
    '''use std::io::{self, Write};

pub fn save(out: &mut impl Write, bytes: &[u8]) -> io::Result<()> {
    out.write_all(bytes)?;
    out.flush()
}''','out.write_all(bytes)?;','out.write(bytes)?;',
    '''#[test]fn witness(){
        #[derive(Default)] struct Sink{v:Vec<u8>,calls:usize}
        impl Write for Sink{
            fn write(&mut self,b:&[u8])->io::Result<usize>{
                self.calls+=1;if self.calls==1{return Err(io::ErrorKind::Interrupted.into())}
                self.v.push(b[0]);Ok(1)
            }
            fn flush(&mut self)->io::Result<()>{Err(io::ErrorKind::BrokenPipe.into())}
        }
        let mut s=Sink::default();assert_eq!(save(&mut s,b"hx").unwrap_err().kind(),io::ErrorKind::BrokenPipe);
        assert_eq!(s.v,b"hx");assert_eq!(s.calls,3);
    }'''),
'bounds_rgba':(
    'Export ink_box(&[u8], width: u32) -> Vec<u32> to JavaScript with wasm-bindgen. Find the top-left-inclusive, bottom-right-exclusive bounds of nontransparent pixels in a row-major RGBA8 tile. Return [left,top,right,bottom]. Return an empty vector for zero width, incomplete rows, no ink or unrepresentable height.',
    '''use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn ink_box(rgba: &[u8], width: u32) -> Vec<u32> {
    let Some(stride) = (width as usize).checked_mul(4).filter(|&n| n > 0) else {
        return vec![];
    };
    if !rgba.len().is_multiple_of(stride) || u32::try_from(rgba.len() / stride).is_err() {
        return vec![];
    }
    let (mut l, mut t, mut r, mut b) = (width, u32::MAX, 0, 0);
    for (i, px) in rgba.chunks_exact(4).enumerate() {
        if px[3] == 0 { continue; }
        let (x, y) = ((i % width as usize) as u32, (i / width as usize) as u32);
        l = l.min(x);
        t = t.min(y);
        r = r.max(x + 1);
        b = b.max(y + 1);
    }
    if r == 0 { vec![] } else { vec![l, t, r, b] }
}''','px[3] == 0','px[0] == 0',
    '''#[test]fn witness(){
        let mut a=[0u8;24];a[0]=255;assert!(ink_box(&a,3).is_empty());
        a[7]=1;a[23]=20;assert_eq!(ink_box(&a,3),[1,0,3,2]);
        for n in [0,4,u32::MAX]{assert!(ink_box(&a,n).is_empty())}
        assert!(ink_box(&a[..23],3).is_empty());
    }'''),
'quantize':(
    'Expose pcm8(&[f32])->Vec<u8> to a web audio client via wasm-bindgen. Map [-1,1] linearly to unsigned [0,255], rounding to the nearest integer with ties upward. Treat NaN as silence and saturate infinities. Avoid intermediate f32 rounding at the midpoint.',
    '''use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn pcm8(input: &[f32]) -> Vec<u8> {
    input.iter().map(|&x| {
        let s = if x.is_nan() { 0.0 } else { f64::from(x).clamp(-1.0, 1.0) };
        if s < 0.0 {
            // For negative inputs reflect the value to preserve strict separation at zero.
            (128.0 - (s.abs() * 127.5).ceil()) as u8
        } else {
            (128.0 + (s * 127.5).floor()).min(255.0) as u8
        }
    }).collect()
}''','s.abs() * 127.5).ceil()','s.abs() * 127.5).floor()',
    '''#[test]fn witness(){
        assert_eq!(pcm8(&[-1., -0.5, -f32::MIN_POSITIVE, -0., 0.5, 1., f32::NAN, f32::INFINITY, f32::NEG_INFINITY]),[0,64,127,128,191,255,128,255,0]);
        for n in -1024..=1024{
            let x=n as f32/1024.;
            assert_eq!(pcm8(&[x])[0],((1.+f64::from(x))*127.5).round() as u8);
        }
    }''')
}
BINDINGS={'bounds_rgba':'ink_box','quantize':'pcm8'}
FIXES={'evict','variation','popover','flush'}


def make(k):
    brief,good,old,new,test=UNITS[k]
    require(good.count(old)==1 and old!=new,k+' mutation')
    bad=good.replace(old,new)
    task=dict(id=k,track='wasm32' if k in BINDINGS else 'rust_repair' if k in FIXES else 'rust_build')
    if k in FIXES:brief+='\n```rust\n'+bad+'\n```'
    prompt=brief+'\nSupply one complete Rust 2024 library in a rust code fence, with no unsafe code or warnings.'
    def wrap(code):return '```rust\n'+code+'\n```'
    item=dict(id='atelier_'+k,mode='instruct',pillar='rust_2024',topic=k,
              messages=[dict(role='user',content=prompt),dict(role='assistant',content=wrap(good))])
    return item,task,wrap(good),wrap(bad),test


def worker():
    src=(HERE/'rust_worker.py').read_text()
    i=src.index("{'deltas':")
    j=src.index("[task['id']]",i)
    return src[:i]+repr(BINDINGS)+src[j:]


def evaluate(base):
    folder=base/'systems'
    folder.mkdir(exist_ok=True)
    original=previous.score.HERE
    with TemporaryDirectory() as tmp:
        try:
            previous.score.HERE=Path(tmp)
            (Path(tmp)/'rust_worker.py').write_text(worker())
            for k in UNITS:
                row,t,good,bad,test=make(k)
                path=folder/(k+'.json')
                if path.exists() and read(path)['materials']==digest(make(k)):
                    if read(path)['good']['passed'] and read(path)['bad']['reason']=='test':continue
                record=dict(materials=digest(make(k)),container=previous.score.IMAGE,worker=sha(worker().encode()))
                for name,raw in [('good',good),('bad',bad)]:
                    g=previous.score.sandbox(t,raw,test)
                    print(k,name,g['passed'],g['reason'],flush=True)
                    if name=='good' and not g['passed']: print(g.get('evidence'),flush=True)
                    record[name]=g
                path.write_text(json.dumps(record,indent=2)+'\n')
        finally:previous.score.HERE=original
    for k in UNITS:verify(base,k)


def verify(base,k):
    data=read(base/'systems'/(k+'.json'))
    require(data['materials']==digest(make(k)) and data['container']==previous.score.IMAGE
            and data['worker']==sha(worker().encode()),k+' proof')
    require(data['good']['passed'] is True and data['bad']['passed'] is False and data['bad']['reason']=='test' and
            data['good']['reason']==('native_test_and_wasm_export' if k in BINDINGS else 'cargo_test'),k+' decision')
    return make(k)[0]


if __name__=='__main__':evaluate(Path(sys.argv[1]))

