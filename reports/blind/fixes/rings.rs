use std::{future::Future, pin::Pin};
pub type Sensor = fn(u8) -> Pin<Box<dyn Future<Output = Result<u8, u8>> + Send>>;

pub fn monitor() -> Sensor {
    |n| {
        Box::pin(async move {
            match n {
                0..=31 => Ok(2 * n),
                _ => Err(9),
            }
        })
    }
}

#[tokio::test]
async fn boundary_readings() {
    let read = monitor();
    assert_eq!(read(31).await, Ok(62));
    assert_eq!(read(32).await, Err(9));
    assert_eq!(read(255).await, Err(9));
}
