use tokio::sync::watch;
/// Wait until a frame newer than seen exists, even when the last writer has just left.
pub async fn newer(rx: &mut watch::Receiver<u64>, seen: u64) -> Option<u64> {
    loop {
        let frame = *rx.borrow_and_update();
        if frame > seen {
            return Some(frame);
        }
        rx.changed().await.ok()?;
    }
}
#[tokio::test]
async fn snapshot_precedes_close() {
    let (tx, mut rx) = watch::channel(12);
    assert_eq!(newer(&mut rx, 2).await, Some(12));
    tx.send(14).unwrap();
    drop(tx);
    assert_eq!(newer(&mut rx, 12).await, Some(14));
    assert_eq!(newer(&mut rx, 14).await, None);
}
