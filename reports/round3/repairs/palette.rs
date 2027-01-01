pub fn remember(colors: &dashmap::DashMap<String, Vec<u32>>, name: String, id: u32) -> usize {
    let mut row = colors.entry(name).or_default();
    if !row.contains(&id) {
        row.push(id)
    }
    row.len()
}
#[test]
fn insertion_order_survives_duplicates() {
    let map = dashmap::DashMap::new();
    for (id, n) in [(12, 1), (4, 2), (12, 2)] {
        assert_eq!(remember(&map, "a".into(), id), n)
    }
    std::thread::scope(|s| {
        for _ in 0..8 {
            s.spawn(|| assert_eq!(remember(&map, "a".into(), 8), 3));
        }
    });
    assert_eq!(*map.get("a").unwrap(), vec![12, 4, 8]);
    assert_eq!(remember(&map, "b".into(), 4), 1);
}
