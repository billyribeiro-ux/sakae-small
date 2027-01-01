use std::sync::{
    Arc,
    atomic::{AtomicU32, Ordering},
};
pub fn track(v: Arc<AtomicU32>) -> (impl Fn(u32), impl Fn() -> u32) {
    let writer = Arc::clone(&v);
    let set = move |n| writer.store(n, Ordering::Release);
    let peek = move || v.load(Ordering::Acquire);
    (set, peek)
}
#[test]
fn returned_handles_stay_live() {
    let original = Arc::new(AtomicU32::new(5));
    let (set, peek) = track(original.clone());
    assert_eq!(peek(), 5);
    original.store(4, Ordering::Release);
    assert_eq!(peek(), 4);
    drop(original);
    std::thread::spawn(move || set(19)).join().unwrap();
    assert_eq!(peek(), 19);
}
