use tokio::sync::oneshot;
pub async fn commit(rx: oneshot::Receiver<Result<u64, String>>) -> Result<u64, String> {
    rx.await.map_err(|_| String::from("writer gone"))?
}
#[tokio::test]
async fn keeps_domain_failure() {
    let (tx, rx) = oneshot::channel();
    tx.send(Err(String::from("full"))).unwrap();
    assert_eq!(commit(rx).await, Err(String::from("full")));
    let (tx, rx) = oneshot::channel();
    drop(tx);
    assert_eq!(commit(rx).await, Err(String::from("writer gone")));
}
