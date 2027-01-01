use std::sync::Arc;
use tokio::sync::{OwnedSemaphorePermit, Semaphore};
pub fn reserve(pool: Arc<Semaphore>, n: u32) -> Option<OwnedSemaphorePermit> {
    if n == 0 {
        return None;
    }
    pool.try_acquire_many_owned(n).ok()
}
#[test]
fn the_handle_owns_the_reservation() {
    let pool = Arc::new(Semaphore::new(8));
    assert!(reserve(pool.clone(), 0).is_none());
    let permit = reserve(pool.clone(), 6).unwrap();
    assert_eq!(pool.available_permits(), 2);
    assert!(reserve(pool.clone(), 3).is_none());
    drop(permit);
    assert_eq!(pool.available_permits(), 8);
    pool.close();
    assert!(reserve(pool, 1).is_none());
}