use dashmap::DashMap;
pub fn pop(mail: &DashMap<u64, String>, id: u64) -> Option<String> {
    mail.remove(&id).map(|(_, v)| v)
}
#[test]
fn one_receiver_wins() {
    let mail = DashMap::new();
    mail.insert(0, "frame".into());
    mail.insert(9, "keep".into());
    std::thread::scope(|s| {
        let handles: Vec<_> = (0..16).map(|_| s.spawn(|| pop(&mail, 0))).collect();
        let found: Vec<_> = handles
            .into_iter()
            .filter_map(|h| h.join().unwrap())
            .collect();
        assert_eq!(found, ["frame"]);
    });
    assert_eq!(pop(&mail, 9).as_deref(), Some("keep"));
}