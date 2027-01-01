use tokio::sync::mpsc::{Sender, error::TrySendError};
pub fn notify(out: &Sender<String>, body: String) -> Result<(), (u16, String)> {
    match out.try_send(body) {
        Ok(()) => Ok(()),
        Err(TrySendError::Closed(msg)) => Err((410, msg)),
        Err(TrySendError::Full(msg)) => Err((429, msg)),
    }
}
#[test]
fn delivered_or_returned() {
    let (tx, mut rx) = tokio::sync::mpsc::channel(1);
    assert_eq!(notify(&tx, "first".into()), Ok(()));
    assert_eq!(notify(&tx, "湯".into()), Err((429, "湯".into())));
    assert_eq!(rx.try_recv().as_deref(), Ok("first"));
    assert!(rx.try_recv().is_err());
    rx.close();
    assert_eq!(notify(&tx, "x".into()), Err((410, "x".into())));
}
