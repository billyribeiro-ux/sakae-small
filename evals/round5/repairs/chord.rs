use tokio::sync::oneshot::Receiver;

pub async fn collect_pair(
    a: Receiver<u32>,
    b: Receiver<u32>,
) -> Option<(u32, u32)> {
    let (left, right) = tokio::try_join!(a, b).ok()?;
    Some((left, right))
}

#[tokio::test]
async fn disconnect_cancels_pending_peer() {
    use tokio::sync::oneshot::channel;
    let (tx, left) = channel();
    let (lost, right) = channel();
    drop(lost);
    let pair = tokio::time::timeout(
        std::time::Duration::from_secs(1), collect_pair(left, right)
    ).await.expect("receiver remained pending");
    assert_eq!(pair, None);
    assert!(tx.is_closed());
}
