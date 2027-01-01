use std::sync::Mutex;
pub fn drain(rack: &Mutex<Vec<Vec<u8>>>) -> Option<Vec<Vec<u8>>> {
    let mut queue = rack.try_lock().ok()?;
    Some(std::mem::take(&mut *queue))
}
#[test]
fn empty_busy_and_poisoned_are_distinct() {
    let rack = Mutex::new(vec![vec![3], vec![], vec![1, 2]]);
    let guard = rack.lock().unwrap();
    assert_eq!(drain(&rack), None);
    drop(guard);
    assert_eq!(drain(&rack), Some(vec![vec![3], vec![], vec![1, 2]]));
    assert_eq!(drain(&rack), Some(vec![]));
    let _ = std::panic::catch_unwind(|| {
        let _lock = rack.lock().unwrap();
        panic!("aborted producer")
    });
    assert!(rack.is_poisoned());
    assert_eq!(drain(&rack), None);
}
