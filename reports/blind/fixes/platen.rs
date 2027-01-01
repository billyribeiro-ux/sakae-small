use std::sync::Arc;
use tokio::sync::Semaphore;

pub async fn inspect<F: std::future::Future<Output = u32>>(
    pool: Arc<Semaphore>,
    sensor: F,
) -> Option<u32> {
    let slot = pool.try_acquire_owned().ok()?;
    let reading = sensor.await;
    drop(slot);
    Some(reading)
}

#[tokio::test]
async fn excludes_a_second_reader() {
    let pool = Arc::new(Semaphore::new(1));
    let reading = inspect(pool.clone(), async {
        assert_eq!(inspect(pool.clone(), async { panic!("busy") }).await, None);
        71
    })
    .await;
    assert_eq!(reading, Some(71));
    assert_eq!(pool.available_permits(), 1);
}
