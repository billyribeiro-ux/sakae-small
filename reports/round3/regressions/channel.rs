use tokio::sync::mpsc::Receiver;
pub async fn first(rx: &mut Receiver<Vec<u8>>) -> Option<Vec<u8>> {
    while let Some(payload) = rx.recv().await {
        if !payload.is_empty() {
            return Some(payload);
        }
    }
    None
}
#[tokio::test]
async fn cancellation_then_drain() {
    let (t, mut r) = tokio::sync::mpsc::channel(4);
    t.send(vec![]).await.unwrap();
    tokio::select! {biased;_=first(&mut r)=>panic!("heartbeat"),_=std::future::ready(())=>{}}
    for byte in [3, 8] {
        t.send(vec![byte]).await.unwrap()
    }
    drop(t);
    assert_eq!(first(&mut r).await, Some(vec![3]));
    assert_eq!(r.try_recv().unwrap(), vec![8]);
    assert_eq!(first(&mut r).await, None);
}