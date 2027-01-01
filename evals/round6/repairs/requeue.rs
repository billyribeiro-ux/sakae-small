use tokio::sync::mpsc::Sender;

pub fn enqueue(sender: &Sender<String>, job: String) -> Result<(), String> {
    sender.try_send(job).map_err(|failure| failure.into_inner())
}

#[test]
fn returns_the_job_on_full_then_closed() {
    let (tx, rx) = tokio::sync::mpsc::channel(1);
    enqueue(&tx, String::from("current")).unwrap();
    let job = String::from("pending");
    let original = job.as_ptr();
    let retry = enqueue(&tx, job).unwrap_err();
    assert_eq!(retry.as_ptr(), original);
    drop(rx);
    let remaining = enqueue(&tx, retry).unwrap_err();
    assert_eq!(remaining.as_ptr(), original);
}
