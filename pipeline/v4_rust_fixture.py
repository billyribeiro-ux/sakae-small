"""Developer-only controls. No corrected file is sent to the model."""
from v4_rust_repair import UPLOAD

SOURCE = '''#![forbid(unsafe_code)]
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
}
'''


def mutants():
    step='    *b.counts.entry(channel).or_default() += 1;'
    return {
        'early_release': SOURCE.replace('let Ok(_permit)', 'let Ok(_)'),
        'wrong_rejection': SOURCE.replace('TOO_MANY_REQUESTS','BAD_REQUEST'),
        'failed_increment': SOURCE.replace('        return StatusCode::INTERNAL',step.replace('channel)','channel.clone())')+'\n        return StatusCode::INTERNAL'),
        'success_not_counted': SOURCE.replace(step,''),
        'leak': SOURCE.replace('return StatusCode::INTERNAL', 'std::mem::forget(_permit); return StatusCode::INTERNAL'),
        'compile': SOURCE.replace('jiff::Timestamp::now()', 'jiff::Timestamp::invalid_constructor()'),
        'missing_own_tests': SOURCE.split('#[cfg(test)]')[0],
        'incorrect_status': SOURCE.replace('StatusCode::NO_CONTENT','StatusCode::OK'),
        'unrelated_test': SOURCE.replace(step,'').replace('assert_eq!(slots.available_permits(),1);','assert_eq!(2+2,4);'),
    }


def fence(code):
    return '```rust\n'+code+'\n```'


def bug_task(task):
    if task['id']!=UPLOAD:raise ValueError('Unknown bug-fix task')
    # Fault is observable under overlap, but the existing sequential test passes.
    defect=mutants()['early_release']
    return dict(task,bug_fix=True,repair_input=(
        "This existing module passes its sequential test but admits overlapping requests. "
        "The first write is still pending when the second one gets through. Fix the actual "
        "lifetime error without changing the API. Keep storage_fault and add a separate #[tokio::test] regression for saturation while a write is pending. "
        "Only change the failing production line. Keep tests last inside #[cfg(test)] mod tests. "
        "The new test must fail on the old version. A noncapturing Writer can inspect available permits "
        "via a static std::sync::OnceLock<Arc<Semaphore>> inside its future, or use two requests with a bounded timeout. "
        "Use the public interface only. Return the entire corrected file, no diff.\n"+fence(defect)))

