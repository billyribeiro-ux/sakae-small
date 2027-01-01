"""Original practice material. Kept outside the locked training package and evaluation prompts."""
from pathlib import Path
import argparse
import json
import subprocess
from infer import HERE, ROOT, inputs, sha
from diagnose import diagnosis
from seal import DATA
from v4_similarity import grams, question, targets

DEST=ROOT/'data/sakae_mini_v4_firstpass_candidate'

# Each mutation models a specific build failure or observable regression.
EXAMPLES = [
("shared_progress",
 "A Rust image resizer should expose a live progress counter to its caller while a worker records how many nonempty bands were processed. Return the counter and a join handle. An empty job must succeed. Provide a tested library implementation.",
 "Copy the Arc handle into the worker. The caller keeps a handle to the same allocation and can observe progress without borrowing the worker stack.",
 "Arc::clone(&progress)", "progress",
 r'''use std::{sync::{Arc,atomic::{AtomicUsize,Ordering}},thread::{self, JoinHandle}};

pub fn measure(bands: Vec<Vec<u8>>) -> (Arc<AtomicUsize>, JoinHandle<()>) {
    let progress = Arc::new(AtomicUsize::new(0));
    let writer = Arc::clone(&progress);
    let handle = thread::spawn(move || {
        for band in bands {
            if !band.is_empty() {
                // No other data is published through this count.
                writer.fetch_add(1, Ordering::Relaxed);
            }
        }
    });
    (progress, handle)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn observers_survive_worker_exit() {
        for (input, expected) in [(vec![],0),(vec![vec![2,5],vec![],vec![7]],2)] {
            let (read, task)=measure(input);
            assert!(task.join().is_ok());
            assert_eq!(read.load(Ordering::Relaxed),expected);
        }
    }
}'''),
("first_revision",
 "Our asset catalogue sometimes replaces a recent revision with a stale event. In a Rust library accept owned asset paths and monotonically increasing u64 revisions. Zero is valid. Report whether the catalogue changed. Include tests for stale, equal and independent keys.",
 "Use the occupied entry to compare and replace the value in one lookup. An explicit vacant branch allows revision zero.",
 "new > *slot.get()", "new >= *slot.get()",
 r'''use std::collections::{BTreeMap,btree_map::Entry};

pub fn publish(db: &mut BTreeMap<String,u64>, path:String, new:u64) -> bool {
    match db.entry(path) {
        Entry::Vacant(slot) => {slot.insert(new);true}
        Entry::Occupied(mut slot) if new > *slot.get() => {slot.insert(new);true}
        _ => false,
    }
}

#[test]
fn order_does_not_decrease() {
    let mut db = BTreeMap::new();
    for (name,version,changed) in [
        ("ink",0,true),("ink",9,true),("ink",3,false),
        ("moss",4,true),("ink",9,false)
    ] {
        assert_eq!(publish(&mut db,name.into(),version),changed);
    }
    assert_eq!(db["ink"],9);
    assert_eq!(db["moss"],4);
}'''),
("cancel_safe_exclusion",
 "A Tokio index rebuild must return Busy immediately while a previous rebuild is pending. No job may be polled after a busy result. Cancelling the active task must free the resource. Implement it in Rust and prove cancellation and contention without sleeps.",
 "Keep the lock guard alive while the future is polled. Dropping the outer future also drops the guard. Use a channel to observe when the competing task is holding the resource.",
 "let _held =", "let _ =",
 r'''use std::future::Future;
use tokio::sync::Mutex;

#[derive(Debug,PartialEq,Eq)]
pub struct Busy;

pub async fn rebuild<T>(lock:&Mutex<()>,job:impl Future<Output=T>) -> Result<T,Busy>{
    let _held = lock.try_lock().map_err(|_|Busy)?;
    Ok(job.await)
}

#[tokio::test]
async fn aborted_future_unlocks(){
    use std::{sync::Arc,future::pending};
    let lock=Arc::new(Mutex::new(()));
    let (tx,rx)=tokio::sync::oneshot::channel();
    let background=Arc::clone(&lock);
    let worker=tokio::spawn(async move{
        rebuild(&background,async move{
            let _=tx.send(());
            pending::<()>().await
        }).await
    });
    assert!(rx.await.is_ok());
    let mut ran=false;
    assert_eq!(rebuild(&lock,async{ran=true}).await,Err(Busy));
    assert!(!ran);
    worker.abort();
    assert!(matches!(worker.await,Err(e) if e.is_cancelled()));
    assert_eq!(rebuild(&lock,async{42}).await,Ok(42));
}'''),
("async_flush",
 "Implement a reusable asynchronous Rust function that archives a sequence of owned byte chunks through a fallible callback. Ignore empty chunks. Preserve order and stop on the first failure. Prove that the callback's error reaches the caller. Use Tokio for tests.",
 "The callback returns a future whose output carries the error. Every successful path including the final iteration returns a result.",
 "Ok(())\n}", "()\n}",
 r'''use std::future::Future;

pub async fn archive<E,F,Op>(frames:Vec<Vec<u8>>,mut send:F)->Result<(),E>
where F:FnMut(Vec<u8>)->Op,Op:Future<Output=Result<(),E>> {
    for frame in frames {
        if !frame.is_empty(){send(frame).await?;}
    }
    Ok(())
}

#[tokio::test]
async fn preserves_failure_boundary(){
    let mut seen=Vec::new();
    let result=archive(vec![vec![],vec![1],vec![2],vec![3]],|v|{
        seen.push(v[0]);
        async move {
            if v==[2]{return Err("storage full");}
            Ok(())
        }
    }).await;
    assert_eq!(result,Err("storage full"));
    assert_eq!(seen,[1,2]);
}

#[tokio::test]
async fn accepts_complete_batch() {
    assert_eq!(archive(vec![vec![5]],|v|async move{
        if v.len()!=1 {return Err(5);}
        Ok(())
    }).await,Ok(()));
}'''),
("typed_boundary",
 "A Rust endpoint needs a TS type for a UUID and a timestamp. Dependencies are uuid with v7 and serde, jiff without serde, ts-rs with default features and serde_json. Return a wire DTO, preserve the typed domain object, and test JSON and TS field representations.",
 "Convert to canonical strings only at the boundary. Derive the wire contracts on fields with both trait implementations.",
 "emitted_at:String", "emitted_at:Timestamp",
 r'''use jiff::Timestamp;
use serde::Serialize;
use ts_rs::TS;
use uuid::Uuid;

pub struct Emission {
    pub id:Uuid,
    pub at:Timestamp,
}

#[derive(Serialize,TS)]
pub struct EmissionView {
    pub id:String,
    pub emitted_at:String,
}

impl From<&Emission> for EmissionView {
    fn from(event:&Emission)->Self{
        Self {id:event.id.to_string(), emitted_at:event.at.to_string()}
    }
}

#[test]
fn matches_transport() -> Result<(),Box<dyn std::error::Error>>{
    let event=Emission{id:Uuid::nil(),at:"2026-03-01T00:15:00+01:00".parse()?};
    let wire=serde_json::to_value(EmissionView::from(&event))?;
    assert_eq!(wire["id"],"00000000-0000-0000-0000-000000000000");
    assert_eq!(wire["emitted_at"],"2026-02-28T23:15:00Z");
    assert_eq!(event.at,wire["emitted_at"].as_str().ok_or("timestamp")?.parse::<Timestamp>()?);
    let decl=EmissionView::decl(&ts_rs::Config::default());
    assert!(decl.contains("id: string") && decl.contains("emitted_at: string"));
    Ok(())
}'''),
("secret_config",
 "A Rust worker using secrecy 0.10.3 must reject an empty or multiline service token at startup. Encapsulate the value and provide a method for authenticating through a caller callback. Debug output and errors must not print token contents. Add leak regression tests.",
 "Validate before constructing the configuration. Keep exposure local to the call and avoid formatting the supplied value in errors.",
 "SecretString", "Secret",
 r'''use secrecy::{ExposeSecret, SecretString};

#[derive(Debug)]
pub struct Credentials(SecretString);

#[derive(Debug,PartialEq,Eq)]
pub struct InvalidToken;

impl Credentials {
    pub fn new(token:String)->Result<Self,InvalidToken>{
        let secret=SecretString::from(token);
        let input=secret.expose_secret();
        if input.trim().is_empty() || input.contains(['\r','\n']){
            return Err(InvalidToken);
        }
        Ok(Self(secret))
    }
    pub fn authenticate(&self,send:impl FnOnce(&str)->bool)->bool {
        send(self.0.expose_secret())
    }
}

#[test]
fn secret_is_redacted()->Result<(),InvalidToken>{
    let sample="synthetic_test_fixture";
    let creds=Credentials::new(sample.into())?;
    assert!(!format!("{creds:?}").contains(sample));
    assert!(creds.authenticate(|s|s==sample));
    for invalid in ["", "   ", "a\rb", "q\n", "\nq"] {
        assert!(matches!(Credentials::new(invalid.into()), Err(InvalidToken)));
    }
    Ok(())
}'''),
("bounded_fan_in",
 "Our Tokio thumbnail workers hand IDs to a single consumer. Build a bounded inbox with cloneable producers. Return the ID separately on overload and on receiver shutdown. Avoid panics for capacity zero or an excessive capacity. Test overflow, recovery, order and disconnection.",
 "Expose only the sending end to producers. Match the full and closed variants so an item can be retried without reconstruction.",
 "Err(Rejected::Backlog(id))", "Err(Rejected::Offline(id))",
 r'''use tokio::sync::{Semaphore,mpsc::{self,error::TrySendError,Receiver,Sender}};

#[derive(Clone)]
pub struct Producer(Sender<u64>);

#[derive(Debug,PartialEq)]
pub enum Rejected {Backlog(u64),Offline(u64)}

pub fn inbox(size:usize)->Option<(Producer,Receiver<u64>)> {
    if !(1..=Semaphore::MAX_PERMITS).contains(&size){return None;}
    let (tx,rx)=mpsc::channel(size);
    Some((Producer(tx),rx))
}

impl Producer {
    pub fn offer(&self,id:u64)->Result<(),Rejected>{
        match self.0.try_send(id) {
            Ok(())=>Ok(()),
            Err(TrySendError::Full(id))=>Err(Rejected::Backlog(id)),
            Err(TrySendError::Closed(id))=>Err(Rejected::Offline(id)),
        }
    }
}

#[test]
fn preserves_jobs_under_pressure()->Result<(), &'static str>{
    assert!(inbox(0).is_none() && inbox(usize::MAX).is_none());
    let (a,mut queue)=inbox(2).ok_or("bad capacity")?;
    let b=a.clone();
    assert_eq!(a.offer(5),Ok(()));
    assert_eq!(b.offer(6),Ok(()));
    assert_eq!(b.offer(7),Err(Rejected::Backlog(7)));
    assert_eq!(queue.try_recv(),Ok(5));
    assert_eq!(b.offer(7),Ok(()));
    assert_eq!(queue.try_recv(),Ok(6));
    assert_eq!(queue.try_recv(),Ok(7));
    drop(queue);
    assert_eq!(a.offer(8),Err(Rejected::Offline(8)));
    Ok(())
}'''),
("one_conversion",
 "Rust rejects a telemetry importer with E0119 after a thiserror migration. Map serde_json::Error into exactly one typed error and also reject an empty batch of u32s. Callers need the original parser error for local diagnostics. Keep the display message stable and test it.",
 "Let the derive generate the conversion. Keep structural parsing separate from the empty batch rule.",
 "#[from]", "#[source]",
 r'''#[derive(Debug,thiserror::Error)]
pub enum ImportError{
    #[error("malformed readings")]
    Decode(#[from] serde_json::Error),
    #[error("no readings")]
    Empty,
}

pub fn readings(body:&[u8])->Result<Vec<u32>,ImportError>{
    let data:Vec<u32>=serde_json::from_slice(body)?;
    if data.is_empty(){return Err(ImportError::Empty);}
    Ok(data)
}

#[test]
fn failures_remain_distinct(){
    use std::error::Error;
    assert!(matches!(readings(b"[]"),Err(ImportError::Empty)));
    let Err(err @ ImportError::Decode(_))=readings(b"[-1]") else {panic!("missing decode failure")};
    assert!(err.source().is_some());
    assert_eq!(err.to_string(),"malformed readings");
    assert_eq!(readings(b"[0,4]").ok(),Some(vec![0,4]));
}'''),
]


def format_rs(src):
    return subprocess.run(['rustfmt','--edition','2024','--emit','stdout'],input=src,
                          text=True,capture_output=True,check=True).stdout.strip()


def verify(folder):
    folder.mkdir(exist_ok=True,parents=True)
    result={}
    rows=[]
    for key,brief,note,old,new,raw in EXAMPLES:
        if old not in raw:
            raise ValueError(key)
        src=format_rs(raw)
        broken=format_rs(raw.replace(old,new,1))
        if src==broken:
            raise ValueError('mutation did not change code')
        good=diagnosis(src,False)
        bad=diagnosis(broken,False)
        print(key,good['status'],good['tests'],bad['status'],str(good['diagnostics'])[:240],flush=True)
        if bad['status']=='failed' and 'test failed' not in bad['tail']:
            raise ValueError('not an assertion failure')
        result[key]=dict(good=good,bad=bad,src=sha(src.encode()),mutant=sha(broken.encode()))
        rows.append(dict(id='practice_'+key,mode='instruct',pillar='rust_2024',topic=key,
            messages=[dict(role='user',content=brief),dict(role='assistant',content=note+'\n\n```rust\n'+src+'\n```')]))
    (folder/'lessons.json').write_text(json.dumps(result,indent=2)+'\n')
    if any(r['good']['status']!='tests_passed' or r['good']['diagnostics'] or
           r['bad']['status'] not in ('compile_failed','failed') for r in result.values()):
        raise ValueError('lesson did not pass verification')
    return rows, result


def nearest(rows):
    items=[grams(f(r)) for f in (question,targets) for r in rows]
    def samples():
        for i,g in enumerate(items):
            yield 'sibling',i,g
        for label in ('fresh','frozen','long','open'):
            for t in inputs(label):
                yield label,None,grams(question(t))
        for name in ['sft_train','sft_valid','dpo_v4_train','rlvr_v4_prompts']:
            for row in map(json.loads,(DATA/(name+'.jsonl')).read_bytes().splitlines()):
                yield name,None,grams(question(row))
                if 'messages' in row or 'chosen' in row:
                    yield name,None,grams(targets(row))
                if 'rejected' in row:
                    yield name,None,grams(row['rejected'])
    maxima={}
    for key,n,b in samples():
        m=maxima.setdefault(key,0)
        for i,g in enumerate(items):
            if i==n or min(len(b),len(g))<=m*max(len(b),len(g)):
                continue
            overlap=len(b&g)
            m=max(m,overlap/(len(b)+len(g)-overlap))
        maxima[key]=m
    if max(maxima.values())>=.80:
        raise ValueError('material overlap')
    return maxima


def build(cache,model):
    from transformers import AutoProcessor
    from sft import encode_row
    from seal import validate
    validate()
    rows,checks=verify(cache)
    proc=AutoProcessor.from_pretrained(str(model),local_files_only=True)
    tok=proc.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    end=tok.convert_tokens_to_ids('<|im_end|>')
    for r in rows:
        obj=encode_row(r,proc,prefix,end,24576,DATA/'vlm_images')
        if obj is None:
            raise ValueError(r['id'])
        target=[k for k in obj['labels'][0].tolist() if k!=-100]
        if target[-1]!=end or r['messages'][-1]['content'] not in tok.decode(target):
            raise ValueError('incomplete training signal '+r['id'])
        checks[r['topic']]['supervised_tokens']=len(target)
    proof=dict(eligible_for_training=False,integrated=False,model_updated=False,
               checks=checks,max_jaccard=nearest(rows),builder=sha(Path(__file__).read_bytes()))
    payload=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode()
    proof['sha256']=sha(payload)
    DEST.mkdir(exist_ok=True)
    (DEST/'practice.jsonl').write_bytes(payload)
    (DEST/'verification.json').write_text(json.dumps(proof,indent=2)+'\n')
    print(len(rows), 'verified', proof['max_jaccard'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('cache',type=Path)
    cli.add_argument('model',type=Path)
    args=cli.parse_args()
    build(args.cache,args.model)

