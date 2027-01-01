use std::{future::Future, sync::Arc};
use tokio::sync::Semaphore;

pub async fn glaze(gate: Arc<Semaphore>, run: impl Future<Output = bool>) -> u16 {
    let Ok(_place) = gate.try_acquire_owned() else {
        return 409;
    };
    if run.await { 201 } else { 422 }
}

#[tokio::test]
async fn cancellation_gives_place_back() {
    let gate = Arc::new(Semaphore::new(1));
    {
        let task = glaze(Arc::clone(&gate), std::future::pending());
        tokio::pin!(task);
        tokio::select! { biased; _=&mut task=>panic!("finished too early"), _=std::future::ready(())=>{} }
        assert_eq!(
            glaze(Arc::clone(&gate), async { panic!("busy") }).await,
            409
        );
    }
    assert_eq!(gate.available_permits(), 1);
    assert_eq!(glaze(Arc::clone(&gate), async { false }).await, 422);
    gate.close();
    assert_eq!(glaze(gate, async { true }).await, 409);
}
