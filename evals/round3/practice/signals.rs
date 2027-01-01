use std::sync::{
    Arc,
    atomic::{AtomicU32, Ordering},
};
/// Only the caller that consumes the last dependency schedules the render.
pub fn countdown(remaining: Arc<AtomicU32>) -> impl Fn() -> bool {
    move || {
        remaining.try_update(Ordering::AcqRel, Ordering::Acquire, |n| n.checked_sub(1)) == Ok(1)
    }
}
#[test]
fn schedules_exactly_once() {
    let remaining = Arc::new(AtomicU32::new(4));
    let done = countdown(Arc::clone(&remaining));
    std::thread::scope(|s| {
        let workers: Vec<_> = (0..12).map(|_| s.spawn(&done)).collect();
        let total = workers
            .into_iter()
            .map(|j| u32::from(j.join().unwrap()))
            .sum::<u32>();
        assert_eq!(total, 1);
    });
    assert_eq!(remaining.load(Ordering::Acquire), 0);
    assert!(!done());
}
