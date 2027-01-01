use std::sync::Arc;
use tokio::sync::{OwnedSemaphorePermit, Semaphore, TryAcquireError};

pub fn enter(pool: &Arc<Semaphore>) -> Result<OwnedSemaphorePermit, &'static str> {
    Arc::clone(pool).try_acquire_owned().map_err(|cause| match cause {
        TryAcquireError::Closed => "closed",
        TryAcquireError::NoPermits => "full",
    })
}

#[test]
fn slot_returns_and_close_is_observable() {
    let pool = Arc::new(Semaphore::new(1));
    let first = enter(&pool).unwrap();
    assert_eq!(enter(&pool).err(), Some("full"));
    drop(first);
    assert_eq!(pool.available_permits(), 1);
    pool.close();
    assert_eq!(enter(&pool).err(), Some("closed"));
}
