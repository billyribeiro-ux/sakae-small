use dashmap::{DashMap, mapref::entry::Entry};
pub fn mark(map: &DashMap<String, u32>, camera: String, frame: u32) -> bool {
    match map.entry(camera) {
        Entry::Occupied(mut row) => {
            if frame <= *row.get() {
                return false;
            }
            row.insert(frame);
        }
        Entry::Vacant(row) => {
            row.insert(frame);
        }
    }
    true
}
#[test]
fn race_has_one_first_writer() {
    let map = DashMap::new();
    std::thread::scope(|s| {
        let jobs: Vec<_> = (0..16)
            .map(|_| s.spawn(|| mark(&map, "A".to_owned(), 0)))
            .collect();
        let wins = jobs
            .into_iter()
            .map(|h| u32::from(h.join().unwrap()))
            .sum::<u32>();
        assert_eq!(wins, 1);
    });
    assert!(mark(&map, "B".into(), 10));
    assert!(mark(&map, "A".into(), u32::MAX));
    assert!(!mark(&map, "A".into(), 0));
    assert_eq!(*map.get("B").unwrap(), 10);
}
