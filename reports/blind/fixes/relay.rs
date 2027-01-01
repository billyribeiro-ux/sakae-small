use std::sync::Arc;

pub fn attach(queue: Arc<Vec<String>>, install: impl FnOnce(Arc<Vec<String>>)) -> usize {
    install(Arc::clone(&queue));
    Arc::strong_count(&queue)
}

#[test]
fn installer_may_retain_or_release() {
    let queue = Arc::new(vec!["one".into()]);
    let mut slot = None;
    assert_eq!(attach(queue.clone(), |handle| slot = Some(handle)), 3);
    assert!(slot.as_ref().is_some_and(|p| Arc::ptr_eq(p, &queue)));
    drop(slot);
    assert_eq!(attach(queue, drop), 1);
}
