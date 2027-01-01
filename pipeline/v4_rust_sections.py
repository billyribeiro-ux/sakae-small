"""Separate edit-mode experiment. Declarations come from the brief, all bodies from the model."""
from dataclasses import dataclass
import re

from v4_rust_fixture import mutants
from v4_rust_repair import UPLOAD, HINTS
from v4_rust_coverage import executable
from v4_rust_guidance import feedback

API = """#![forbid(unsafe_code)]
use std::sync::Arc;
use axum::{body::Bytes, extract::{Path, State}, http::StatusCode, routing::post, Router};
use dashmap::DashMap;
use tokio::sync::Semaphore;
pub type Writer = fn(String, Vec<u8>) -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<(), ()>> + Send>>;
#[derive(Clone)]
struct App { counts: Arc<DashMap<String, u64>>, slots: Arc<Semaphore>, write: Writer }"""
ROUTE = "pub fn router(counts: Arc<DashMap<String,u64>>, slots: Arc<Semaphore>, write: Writer) -> Router"
ACTION = "async fn upload(State(app): State<App>, Path(channel): Path<String>, body: Bytes) -> StatusCode"
IMPORTS = """use super::*;
    use axum::{body::Body, http::Request};
    use tower::ServiceExt;"""
PAIR = "#[tokio::test]\nasync fn storage_errors()"
CHECK = "#[tokio::test]\nasync fn saturation()"
TEST_HINT = """Use one real request per iteration. A different test uses:
let req = Request::post("/metrics/staging").body(Body::from("abc")).unwrap();
let response = service.clone().oneshot(req).await.unwrap();
assert_eq!(response.status(), StatusCode::OK);
Request and Body are imported. Use the actual path and expectations in this task.
Call router with a fresh Arc<DashMap<String,u64>>, slots.clone() and an explicitly typed Writer. Writer takes two arguments, is noncapturing and returns a pinned boxed async Result<(),()>. No mocks, spawns or helper functions."""
PATH = "The path is POST /v4rl/v4r_01/{channel}. In a test substitute a channel name for the brace segment."


@dataclass(frozen=True)
class Section:
    name: str
    request: str
    start: str

    def prompt(self, tok, diagnostics=None, draft=None):
        parts=["Complete only the requested part of an existing Rust 2024 file. All imports exist. "
               "Return just that part in one rust fence without comments or explanations.",self.request]
        if diagnostics:
            note="Compiler or test feedback:\n"+"\n".join(diagnostics)
            parts += ["This previous section failed. Correct the issue and keep unrelated behavior intact.",
                      draft,note,feedback(note)]
        text=tok.apply_chat_template([dict(role="user",content="\n\n".join(parts))],
                                     enable_thinking=False,tokenize=False,add_generation_prompt=True)
        return tok.encode(text+"```rust\n"+self.start,add_special_tokens=False)


def sections(task):
    if task["id"]!=UPLOAD:
        raise ValueError("No section contract")
    if not task.get("bug_fix"):
        return [
            Section("route",HINTS["axum_sem"]+"\n"+API+"\n"+ACTION+"\n"+PATH+
                " Build only router. Route to upload and bind App with with_state. Do not add middleware.",ROUTE+" {\n"),
            Section("action",API+"""
Only generate the upload function, 10-14 lines. No tests, other types, comments or helpers.
1. Match app.slots.clone().try_acquire_owned() into a named guard, returning 429 on Err. The permit is already a guard with automatic release. No option conversion, manual drop or second attempt.
2. Capture jiff::Timestamp::now() without formatting.
3. Call (app.write) with channel.clone() and body.to_vec() exactly once, await, and return 500 on Err.
4. Only on success, increment the original channel's u64 count by one and return 204. No map guards across an await.
All paths return a StatusCode. No ?, unwrap or expect.
DashMap example for a histogram of plain u64 values: *histogram.entry(label).or_default() += amount;""",ACTION+" {\n"),
            Section("pair",API+"\n"+ROUTE+"\n"+IMPORTS+"\n"+PATH+"\n"+TEST_HINT+"""
Write only the async test. Create a one-slot semaphore, then a Writer that always returns Err(()). Send two successive requests in a loop. Both requests must return HTTP 500. After each request assert one free permit on slots. Use the public API. No need to access state via the router.""",PAIR+" {\n")]
    faulty=mutants()["early_release"]
    prod,tests=faulty.split("#[cfg(test)]")
    return [
        Section("edit",prod+"""
try_acquire_owned returns Result. A second upload gets through while storage is still busy. Keep the Ok variant, method chain and else branch identical. Change just the inner pattern to hold the permit until scope exit. Output the complete modified line only.""",""),
        Section("regression",ROUTE+"\n"+tests+"\n"+PATH+"\n"+TEST_HINT+"""
Write only a new test to detect premature permit release during storage. Use a test-local static std::sync::OnceLock<Arc<Semaphore>>. Store a clone with .set(...).unwrap(). Use a one-slot semaphore. Inside the noncapturing writer's async block, assert the shared semaphore has no free permits, then return Ok(()). Send just one POST. Check status 204 and one permit available afterwards. No second request or extra functions.""",CHECK+" {\n")]


def assemble(task, parts):
    if not task.get("bug_fix"):
        return "\n\n".join([API,parts["route"],parts["action"],"#[cfg(test)]\nmod tests {\n    "+
            IMPORTS+"\n"+parts["pair"]+"\n}"])
    source=mutants()["early_release"]
    old,=[line for line in source.splitlines() if "try_acquire_owned" in line]
    if source.count(old)!=1 or not source.rstrip().endswith("}"):
        raise ValueError("Repair fixture drift")
    return source.replace(old,parts["edit"],1).rstrip()[:-1]+parts["regression"]+"\n}\n"


def extract(section, raw):
    # A model sometimes continues with an unrelated second item. Keep exactly
    # its first function. Never add a brace or change an expression on failure.
    code=section.start+raw.split(chr(96)*3,1)[0].rstrip()
    if section.name=="edit":
        return code
    depth=0
    for i,ch in enumerate(executable(code)):
        if ch=="{":
            depth+=1
        elif ch=="}":
            depth-=1
            if depth==0:
                return code[:i+1]
    return code


def affected(parts, text, grade):
    """Regenerate only sections attributed by the compiler. Never patch model tokens."""
    lines=set()
    for error in grade["diagnostics"]:
        if match:=re.search(r"\bL(\d+):",error):
            lines.add(int(match[1]))
    selected=set()
    for name,body in parts.items():
        start=text[:text.index(body)].count("\n")+1
        if not body.strip() or any(start<=n<=start+body.count("\n") for n in lines):
            selected.add(name)
    return selected or set(parts)
