use dashmap::DashMap;
use std::collections::BTreeSet;
pub fn arrive(waiting: &DashMap<u64, BTreeSet<u32>>, job: u64, worker: u32) -> bool {
    let mut arrivals = waiting.entry(job).or_default();
    arrivals.insert(worker) && arrivals.len() == 3
}
#[test]
fn retries_do_not_form_a_quorum() {
    let active = DashMap::new();
    assert!(!arrive(&active, 1, 20));
    assert!(!arrive(&active, 1, 21));
    assert!(!arrive(&active, 2, 22));
    assert!(arrive(&active, 1, 22));
    assert!(!arrive(&active, 1, 22));
    assert!(!arrive(&active, 1, 23));
}
