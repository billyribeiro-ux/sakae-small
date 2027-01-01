use std::sync::atomic::{AtomicU32, Ordering};

pub fn reserve(next: &AtomicU32, n: u32) -> Option<u32> {
    if n == 0 {
        return None;
    }
    let mut start = next.load(Ordering::Relaxed);
    loop {
        let end = start.checked_add(n)?;
        match next.compare_exchange_weak(start, end, Ordering::Relaxed, Ordering::Relaxed) {
            Ok(old) => return Some(old),
            Err(actual) => start = actual,
        }
    }
}

#[test]
fn last_range_is_consumed_once() {
    let next = AtomicU32::new(u32::MAX - 1);
    assert_eq!(reserve(&next, 2), None);
    assert_eq!(reserve(&next, 1), Some(u32::MAX - 1));
    assert_eq!(reserve(&next, 1), None);
    assert_eq!(reserve(&next, 0), None);
    assert_eq!(next.load(Ordering::Relaxed), u32::MAX);
}
