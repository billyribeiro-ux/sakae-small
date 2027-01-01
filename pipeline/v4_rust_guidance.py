"""Public API declarations and a design checklist. No production implementation or acceptance code."""
import re
from v4_rust_repair import UPLOAD

AXUM = """Return one complete rust fenced src/lib.rs and nothing else. No analysis. Rust 2024.
Rules for all files: stable Rust, no main, no extra crates, no unsafe, no unwrap, expect, panic or ? in the production handler. Tests can unwrap. Keep it concise.
Reference syntax from separate examples, not part of this file:
- Synchronous Result in a non-Result function: let Ok(reader) = File::open(name) else { return 403; };
- For DashMap<String,u64>, update under a temporary guard. Example: *histogram.entry(label).or_default() += amount; No atomics.
- Semaphore::try_acquire_owned is synchronous and returns Result, not Option. Use let-else exactly as in the File::open pattern. Do not convert it.
- An owned guard is released at scope exit. A wildcard discards it. Do not call drop or another acquire.
- Function pointer field: (config.save)(name.clone(), bytes.to_vec()).await.is_err()
- Coerce futures by typing the binding, e.g. let send: Callback = |_,_| Box::pin(async { Ok(()) });
- tower 0.5: let req = Request::post("/other").body(Body::from("test")).unwrap();
  let res = svc.clone().oneshot(req).await.unwrap();
  assert_eq!(res.status(), StatusCode::OK);
No make_service, no .state(), no second check or invented retry logic. The harness exercises concurrency."""


BUILD = """Implement this file by filling in the comments in the following outline. Preserve all declarations and the loop. Implement every comment in Rust. Remove the comments. The caller exercises overlapping writes. Your test must exercise failure and retry. A permanently failing writer will fail both times. Do not add any other fields, routes, utilities or tests.

#![forbid(unsafe_code)]
use std::sync::Arc;
use axum::{Router, body::Bytes, extract::{Path, State}, http::StatusCode, routing::post};
use dashmap::DashMap;
use tokio::sync::Semaphore;
pub type Writer = fn(String, Vec<u8>) -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<(), ()>> + Send>>;

#[derive(Clone)]
struct App { counts: Arc<DashMap<String, u64>>, slots: Arc<Semaphore>, write: Writer }

pub fn router(counts: Arc<DashMap<String, u64>>, slots: Arc<Semaphore>, write: Writer) -> Router {
    // Register the required POST route with post(upload) and bind App with .with_state only. No layers.
}

async fn upload(State(app): State<App>, Path(channel): Path<String>, body: Bytes) -> StatusCode {
    // Use match on app.slots.clone().try_acquire_owned() to bind an owned guard to _held.
    // The Ok arm yields the guard. The Err arm exits the handler with HTTP 429. No conversion, no ?, no .ok_or().
    // Assign jiff::Timestamp::now() to an unused local. No conversion.
    // Call the function pointer (app.write) with channel.clone() and body.to_vec(). Await and return 500 on failure.
    // Apply the histogram idiom above to app.counts with channel and an increment of one. Return 204.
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
        // Bind svc by calling router. The second argument MUST be slots.clone() because the test later reads slots. Pass counts and fail by value.
        for _ in 0..2 {
            // Use svc.clone().oneshot(req) exactly as in the example. Each iteration consumes one Router clone.
            // POST to /v4rl/v4r_01/demo, expect INTERNAL_SERVER_ERROR. Never reuse req or Body.
            // Assert that slots.available_permits() equals one. Never acquire a permit in a test.
        }
    }
}"""

BUG = """Apply the RAII rule to the handler before writing tests. A bare underscore is a wildcard. It immediately discards the owned resource. An identifier starting with an underscore is a real binding and holds it through every await until scope exit. For example, let Ok(_stream) = File::open(name) else { return; }; keeps a file open. Use an immutable name beginning with an underscore for the unused guard. No mut, no lint suppression and no compiler warnings. Keep the original let-else and the 429 branch exactly. The only production edit allowed is changing the single token between the parentheses of the Ok pattern. No extra statements or conversions. Do not refactor. Preserve storage_fault exactly, including its loop.
Inside mod tests, add ONE new #[tokio::test] called saturation. Use this outline and fill the comments:
    #[tokio::test]
    async fn saturation() {
        static WATCH: std::sync::OnceLock<Arc<Semaphore>> = std::sync::OnceLock::new();
        let slots = Arc::new(Semaphore::new(1));
        WATCH.set(slots.clone()).unwrap();
        let probe: Writer = |_,_| Box::pin(async {
            // Use assert_eq! to verify zero free permits through WATCH.get().unwrap() while writing. Do not acquire.
            // End this future with Ok(()) after the assertion. No trailing semicolon.
        });
        // Construct the router using an empty shared map, slots.clone() and probe.
        // Send exactly ONE post as in storage_fault. After its completion check 204 and ONE available permit.
    }
Verify the production change is confined to one token and the new regression has one POST. Do not send a second request in this test. No helper functions, task spawning, global counters, timeouts, or additional imports."""


def feedback(text):
    """Map public diagnostic classes to API constraints without rewriting a submission."""
    marker="Compiler or test feedback:"
    if marker not in text:
        return ""
    note=text.rsplit(marker,1)[-1]
    checks=[]
    # Render only the bounded edit suggested by rustc, on the model's own
    # submitted line. The next full-file response is graded unmodified.
    opening="Failed draft:\n"+chr(96)*3+"rust\n"
    draft=text.rsplit(opening,1)[-1].split("\n"+chr(96)*3,1)[0].splitlines() if opening in text else []
    for line,column in re.findall(r"rustc suggests inserting \.clone\(\) at L(\d{1,6}):(\d{1,5})",note):
        n,col=int(line),int(column)-1
        if not 0<n<=len(draft):
            continue
        source=draft[n-1]
        if 0<col<=len(source)<=200 and re.search(r"\w$",source[:col]) and source[col:col+1] in (",",")",".",";"):
            replacement=source[:col]+".clone()"+source[col:]
            checks.append(f"Compiler suggestion on your line {n}. Replace {source.strip()!r} with {replacement.strip()!r}.")
    if checks:
        checks.append("Use this change at the ownership transfer. Re-emit the whole corrected file.")
    if "E0382" in note and any(".get_mut(" in line for line in draft):
        # Cloning avoids the move but leaves an unnecessary second lookup and a panic path.
        return (
            "The entry API already returns the write guard. Remove the entire lookup/update sequence, "
            "including get_mut and unwrap. Use a single statement following this independent histogram "
            "example exactly: *histogram.entry(label).or_default() += 1; "
            "Consume the key only at the entry call. Keep the passing portions unchanged, "
            "then emit the complete corrected file."
        )
    if "E0277" in note and ("operator" in note or "FromResidual" in note):
        checks.append(
            "The handler returns StatusCode. Question-mark propagation cannot work here. "
            "Remove the map_err chain and the question mark. Restore the original let-else expression, "
            "preserving its early exit and binding the successful value to a named local."
        )
    for needle,rule in [
        ("Unit test failed","One slot is busy while inside the writer. After the response the same slot is free again, including errors. Check your assertions."),
        ("Body","Rebuild a request with Body::from a plain string literal for every oneshot. Body is not Clone."),
        ("ok_or","try_acquire_owned returns Result. Remove ok_or. Match Ok and Err directly. Never use ? in a StatusCode handler."),
        ("E0382","Clone at the FIRST consuming use. Check the key passed into the Writer, the slots argument to router, and the receiver of each oneshot in the loop."),
        ("is not a future","Only await async operations. The synchronous try_acquire_owned call belongs only in the handler. Observe capacity in tests with available_permits()."),
        ("Layer<Route>","Supply state with Router::with_state, never with a middleware layer."),
        ("E0271","A Writer must return a Result. Return Ok(()) from the future after the assertion rather than unit."),
        ("E0425","Check every local binding. Define the writer before constructing the router."),
        ("E0308","Check fn pointer coercion by explicitly annotating a noncapturing closure's binding with Writer."),
        ("E0433","Put use axum::{body::Body, http::Request} and use tower::ServiceExt in mod tests."),
        ("E0368","A RefMut needs dereferencing on the left side of a compound assignment."),
        ("ineffective","Make the added test assert the in-flight state inside the async writer. Reading and discarding a count does not verify a lifetime."),
        ("E0277","Use Body::from with a plain string. Question-mark propagation needs a Result return type."),
        ("RefMut","This map stores u64. Use * on the entry guard. Never use atomic methods."),
        ("Router","Clone the Router, pass one POST request to oneshot, await, unwrap in tests. Call status on the resulting response."),
        ("E0599","Replace invented methods with the documented public API. Result is not Option."),
        ("slot was released","The failed draft releases the resource before the await. Inspect the success pattern of the acquisition. Replace the wildcard with a named local identifier starting with an underscore. Check this line actually changed before sending the file."),
    ]:
        if needle=="E0277" and any(item in note for item in ("is not a future","Layer<Route>","operator","FromResidual")):
            continue
        if needle in note:
            checks.append(rule)
    return "Fix every compiler or test issue before responding. "+' '.join(checks)


def guide(task, messages):
    if (task.get("track"),task.get("subtrack"),task.get("id")) == ("rust_2024","axum_sem",UPLOAD):
        # Separate the feature contract from the test fixture. The developer's
        # own regression and the caller's concurrency checks run independently.
        prompt = task['prompt'].replace("jiff 1.1.1","jiff 1.2.0")
        from v4_rust_repair import PORT,HINTS
        brief = "External acceptance scenario and product brief:\n"+prompt+"\n"+PORT+"\n"+HINTS["axum_sem"]
        messages[-1]["content"]="\n\n".join(filter(None,[
            brief, AXUM, task.get("repair_input"), BUG if task.get("bug_fix") else BUILD,
            feedback(task.get("repair_input",""))
        ]))
    return messages
