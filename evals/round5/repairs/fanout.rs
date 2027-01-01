use std::{future::Future, pin::Pin, sync::Arc};

type Count = Pin<Box<dyn Future<Output = usize> + Send>>;

pub fn lookup(src: Arc<[u8]>) -> impl Fn(u8) -> Count {
    move |target| {
        let bytes = Arc::clone(&src);
        Box::pin(async move {
            bytes.iter().copied().filter(|byte| *byte == target).count()
        })
    }
}

#[tokio::test]
async fn independent_owners() {
    let (a,b) = {
        let search = lookup(Arc::from([2,2,3]));
        (search(2), search(3))
    };
    assert_eq!(tokio::join!(a,b), (2,1));
}
