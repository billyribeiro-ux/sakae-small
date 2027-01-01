use std::{future::Future, pin::Pin};
type Encoded = Pin<Box<dyn Future<Output = Result<Vec<u8>, usize>> + Send>>;
pub type Encode = fn(String) -> Encoded;
pub fn encoder(limit: usize) -> impl Fn(String) -> Encoded {
    move |s| {
        Box::pin(async move {
            match s.len().checked_sub(limit) {
                Some(extra) if extra != 0 => Err(extra),
                _ => Ok(s.into_bytes()),
            }
        })
    }
}
#[tokio::test]
async fn counts_bytes_without_truncating() {
    let f = encoder(4);
    assert_eq!(f("🌗".into()).await, Ok("🌗".as_bytes().to_vec()));
    assert_eq!(f("🌗a".into()).await, Err(1));
    assert_eq!(encoder(0)(String::new()).await, Ok(vec![]));
    assert_eq!(encoder(usize::MAX)("ab".into()).await, Ok(vec![97, 98]));
}
