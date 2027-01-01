use std::{future::Future, pin::Pin};
pub type Persist = fn(Vec<u8>) -> Pin<Box<dyn Future<Output = Result<usize, u8>> + Send>>;

pub fn recorder() -> Persist {
    |bytes| {
        let n = bytes.len();
        Box::pin(async move {
            if n == 0 {
                return Err(2);
            }
            if n > 75 {
                return Err(3);
            }
            Ok(n)
        })
    }
}

#[tokio::test]
async fn exact_length_bounds() {
    let write = recorder();
    for n in 0..=100 {
        let expected = match n {
            0 => Err(2),
            1..=75 => Ok(n),
            _ => Err(3),
        };
        assert_eq!(write(vec![1; n]).await, expected);
    }
}
