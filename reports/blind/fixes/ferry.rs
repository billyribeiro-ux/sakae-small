use std::sync::Arc;
use tokio::sync::{OwnedSemaphorePermit, Semaphore};

pub fn desk(capacity: usize) -> (Arc<Semaphore>, impl Fn() -> Option<OwnedSemaphorePermit>) {
    let owner = Arc::new(Semaphore::new(capacity));
    let counter = Arc::clone(&owner);
    let issue = move || Arc::clone(&counter).try_acquire_owned().ok();
    (owner, issue)
}

#[test]
fn close_prevents_reissue() {
    let (owner, take) = desk(1);
    let ticket = take();
    assert!(ticket.is_some() && take().is_none());
    drop(ticket);
    assert_eq!(owner.available_permits(), 1);
    owner.close();
    assert!(take().is_none());
    assert!(desk(0).1().is_none());
}
