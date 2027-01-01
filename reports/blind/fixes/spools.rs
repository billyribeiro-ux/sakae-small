use dashmap::DashMap;

pub fn spend(ledger: &DashMap<String, u64>, spool: String, metres: u64) -> (String, u64) {
    let total = {
        let mut entry = ledger.entry(spool.clone()).or_insert(0);
        *entry = entry.saturating_add(metres);
        *entry
    };
    (spool, total)
}

#[test]
fn preserves_owned_name_and_saturates() {
    let ledger = DashMap::new();
    assert_eq!(spend(&ledger, "cyan".into(), u64::MAX - 1).1, u64::MAX - 1);
    assert_eq!(spend(&ledger, "cyan".into(), 5), ("cyan".into(), u64::MAX));
    assert_eq!(spend(&ledger, "grey".into(), 0).1, 0);
}
