use std::sync::atomic::{AtomicU32, Ordering};

pub fn refund(used: &AtomicU32, amount: u32) -> u32 {
    let mut current = used.load(Ordering::Relaxed);
    loop {
        let delta = current.min(amount);
        if delta == 0 {
            return 0;
        }
        match used.compare_exchange_weak(
            current, current - delta, Ordering::AcqRel, Ordering::Relaxed
        ) {
            Ok(_) => return delta,
            Err(actual) => current = actual,
        }
    }
}

#[test]
fn never_wraps() {
    let used = AtomicU32::new(7);
    assert_eq!(refund(&used, u32::MAX), 7);
    assert_eq!(refund(&used, 1), 0);
}
