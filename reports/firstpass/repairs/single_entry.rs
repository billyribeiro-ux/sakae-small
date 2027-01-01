#![forbid(unsafe_code)]
use std::sync::Arc;
use axum::{Router, body::Bytes, extract::{Path, State}, http::StatusCode, routing::post};
use dashmap::DashMap;
use tokio::sync::Semaphore;
pub type Writer = fn(String, Vec<u8>) -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<(), ()>> + Send>>;

#[derive(Clone)]
struct App { counts: Arc<DashMap<String, u64>>, slots: Arc<Semaphore>, write: Writer }

pub fn router(counts: Arc<DashMap<String, u64>>, slots: Arc<Semaphore>, write: Writer) -> Router {
    let app = App { counts, slots, write };
    Router::new().route("/v4rl/v4r_01/{channel}", post(upload)).with_state(app)
}

async fn upload(State(app): State<App>, Path(channel): Path<String>, body: Bytes) -> StatusCode {
    let _held = match app.slots.clone().try_acquire_owned() {
        Ok(permit) => permit,
        Err(_) => return StatusCode::TOO_MANY_REQUESTS,
    };
    let _now = jiff::Timestamp::now();
    let res = (app.write)(channel.clone(), body.to_vec()).await;
    if res.is_err() {
        return StatusCode::INTERNAL_SERVER_ERROR;
    }
    *app.counts.entry(channel).or_default() += 1;
    StatusCode::NO_CONTENT
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::{body::Body, http::Request};
    use tower::ServiceExt;

    #[tokio::test]
    async fn retries_after_error() {
        let counts = Arc::new(DashMap::new());
        let slots = Arc::new(Semaphore::new(1));
        let fail: Writer = |_, _| Box::pin(async { Err(()) });
        let svc = router(counts.clone(), slots.clone(), fail);
        for _ in 0..2 {
            let req = Request::post("/v4rl/v4r_01/demo")
                .header("content-type", "application/octet-stream")
                .body(Body::from("test"))
                .unwrap();
            let res = svc.clone().oneshot(req).await.unwrap();
            assert_eq!(res.status(), StatusCode::INTERNAL_SERVER_ERROR);
            assert_eq!(slots.available_permits(), 1);
        }
    }
}
