#![forbid(unsafe_code)]
use std::sync::Arc;
use axum::{Router, body::Bytes, extract::{Path,State}, http::StatusCode, routing::post};
use dashmap::DashMap;
use tokio::sync::Semaphore;
pub type Writer = fn(String, Vec<u8>)->std::pin::Pin<Box<dyn std::future::Future<Output=Result<(),()>> + Send>>;

#[derive(Clone)]
struct Backend { slots: Arc<Semaphore>, counts: Arc<DashMap<String,u64>>, write: Writer }

async fn upload(State(b):State<Backend>, Path(channel):Path<String>, data:Bytes)->StatusCode {
    let Ok(_permit) = b.slots.clone().try_acquire_owned() else { return StatusCode::TOO_MANY_REQUESTS; };
    let _time = jiff::Timestamp::now();
    if (b.write)(channel.clone(),data.to_vec()).await.is_err() {
        return StatusCode::INTERNAL_SERVER_ERROR;
    }
    *b.counts.entry(channel).or_default() += 1;
    StatusCode::NO_CONTENT
}

pub fn router(counts:Arc<DashMap<String,u64>>,slots:Arc<Semaphore>,write:Writer)->Router {
    Router::new().route("/v4rl/v4r_01/{channel}",post(upload)).with_state(Backend{slots,counts,write})
}

#[cfg(test)]
mod tests {
    use super::*;
    use tower::ServiceExt;
    use axum::{body::Body,http::Request};
    #[tokio::test]
    async fn storage_fault() {
        let slots=Arc::new(Semaphore::new(1));
        let app=router(Arc::new(DashMap::new()),slots.clone(),|_,_|Box::pin(async{Err(())}));
        for _ in 0..2 {
            let req=Request::post("/v4rl/v4r_01/proof").body(Body::from("packet")).unwrap();
            assert_eq!(app.clone().oneshot(req).await.unwrap().status(),500);
            assert_eq!(slots.available_permits(),1);
        }
    }
    #[tokio::test]
    async fn saturation() {
        static WATCH: std::sync::OnceLock<Arc<Semaphore>> = std::sync::OnceLock::new();
        let slots = Arc::new(Semaphore::new(1));
        WATCH.set(slots.clone()).unwrap();
        let probe: Writer = |_,_| Box::pin(async {
            // Use assert_eq! to verify zero free permits through WATCH.get().unwrap() while writing. Do not acquire.
            // End this future with Ok(()) after the assertion. No trailing semicolon.
            assert_eq!(WATCH.get().unwrap().available_permits(), 0);
            Ok(())
        });
        // Construct the router using an empty shared map, slots.clone() and probe.
        // Send exactly ONE post as in storage_fault. After its completion check 204 and ONE available permit.
        let app = router(Arc::new(DashMap::new()), slots.clone(), probe);
        let req = Request::post("/v4rl/v4r_01/proof").body(Body::from("packet")).unwrap();
        let res = app.oneshot(req).await.unwrap();
        assert_eq!(res.status(), StatusCode::NO_CONTENT);
        assert_eq!(slots.available_permits(), 1);
    }
}
