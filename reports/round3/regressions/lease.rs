use std::sync::Arc;
pub fn serve(data: Arc<[u8]>) -> (Arc<[u8]>, impl Fn() -> Arc<[u8]>) {
    (Arc::clone(&data), move || Arc::clone(&data))
}
#[test]
fn ownership_outlives_factory() {
    let (source, read) = serve(Arc::from([0, 1]));
    let a = read();
    let b = read();
    drop(read);
    assert!(Arc::ptr_eq(&a, &b) && Arc::ptr_eq(&a, &source));
    drop(source);
    assert_eq!(&*a, &[0, 1]);
}