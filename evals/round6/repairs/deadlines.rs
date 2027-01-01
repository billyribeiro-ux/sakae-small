use std::time::Duration;
use tokio::sync::mpsc::{Receiver, error::TryRecvError};

pub async fn receive(rx: &mut Receiver<u32>, limit: Duration) -> Result<u32, &'static str> {
    match rx.try_recv() {
        Ok(value) => Ok(value),
        Err(TryRecvError::Disconnected) => Err("gone"),
        Err(TryRecvError::Empty) if limit.is_zero() => Err("busy"),
        Err(TryRecvError::Empty) => tokio::time::timeout(limit, rx.recv())
            .await.map_err(|_| "busy")?.ok_or("gone"),
    }
}

#[tokio::test]
async fn timeout_does_not_consume_the_next_frame() {
    let (tx, mut rx) = tokio::sync::mpsc::channel(1);
    assert_eq!(receive(&mut rx, Duration::from_millis(2)).await, Err("busy"));
    tx.send(42).await.unwrap();
    drop(tx);
    assert_eq!(receive(&mut rx, Duration::ZERO).await, Ok(42));
    assert_eq!(receive(&mut rx, Duration::ZERO).await, Err("gone"));
}
