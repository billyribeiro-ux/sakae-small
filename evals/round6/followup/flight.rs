use tokio::sync::watch;

pub async fn latest(rx: &mut watch::Receiver<u64>) -> Option<u64> {
    rx.changed().await.ok()?;
    Some(*rx.borrow_and_update())
}

#[tokio::test]
async fn final_version_after_disconnect_is_seen_only_once() {
    let (tx, mut rx) = watch::channel(1);
    tx.send_replace(4);
    tx.send_replace(9);
    drop(tx);
    assert_eq!(latest(&mut rx).await, Some(9));
    assert_eq!(latest(&mut rx).await, None);
}
