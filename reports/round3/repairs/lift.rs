pub async fn launch<F: std::future::Future<Output = Result<u64, u8>>>(
    lane: &tokio::sync::Semaphore,
    work: F,
) -> Result<u64, u8> {
    let Ok(_permit) = lane.try_acquire() else {
        return Err(1);
    };
    work.await
}
#[tokio::test]
async fn cancellation_and_failure_release_the_lane() {
    let lane = tokio::sync::Semaphore::new(1);
    {
        let job = launch(&lane, std::future::pending());
        tokio::pin!(job);
        tokio::select! {biased;_= &mut job=>panic!("early completion"),_=std::future::ready(())=>{}}
        assert_eq!(launch(&lane, async { panic!("busy") }).await, Err(1));
    }
    assert_eq!(launch(&lane, async { Err(12) }).await, Err(12));
    assert_eq!(launch(&lane, async { Ok(12) }).await, Ok(12));
    lane.close();
    assert_eq!(launch(&lane, async { panic!("closed") }).await, Err(1));
}
