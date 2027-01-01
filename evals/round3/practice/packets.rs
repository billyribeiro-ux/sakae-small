use std::{future::Future, pin::Pin};
type Pending = Pin<Box<dyn Future<Output = Option<Vec<u8>>> + Send>>;
pub fn packet(header: Vec<u8>) -> impl Fn(Vec<u8>) -> Pending {
    move |data| {
        let mut prefix = header.clone();
        Box::pin(async move {
            let len = u16::try_from(data.len()).ok()?;
            prefix.extend_from_slice(&len.to_be_bytes());
            prefix.extend(data);
            Some(prefix)
        })
    }
}
#[tokio::test]
async fn independent_frames() {
    let frame = packet(vec![9, 8]);
    let a = frame(vec![2]);
    let b = frame(Vec::new());
    drop(frame);
    assert_eq!(b.await, Some(vec![9, 8, 0, 0]));
    assert_eq!(a.await, Some(vec![9, 8, 0, 1, 2]));
    assert!(packet(vec![])(vec![1; 65536]).await.is_none());
}
