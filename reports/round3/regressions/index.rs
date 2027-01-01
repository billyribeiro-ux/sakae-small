use dashmap::DashMap;
pub fn hit(m: &DashMap<u64, u16>, key: u64) -> u16 {
    let mut slot = m.entry(key).or_default();
    let before = *slot;
    *slot = before.saturating_add(1);
    before
}
#[test]
fn racing_counts_saturate() {
    let m = DashMap::new();
    m.insert(5, u16::MAX - 9);
    std::thread::scope(|scope| {
        for _ in 0..8 {
            scope.spawn(|| {
                for _ in 0..50 {
                    hit(&m, 5);
                    hit(&m, 6);
                }
            });
        }
    });
    assert_eq!(hit(&m, 5), u16::MAX);
    assert_eq!(hit(&m, 6), 400);
}