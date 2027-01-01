pub fn stamp(items: &dashmap::DashMap<String, u32>, label: String) -> u32 {
    let mut count = items.entry(label).or_insert(0);
    let next = count.saturating_add(1);
    *count = next;
    next
}

#[test]
fn existing_new_and_full() {
    let items = dashmap::DashMap::new();
    assert_eq!(stamp(&items, "B".into()), 1);
    assert_eq!(stamp(&items, "B".into()), 2);
    items.insert("A".into(), u32::MAX);
    assert_eq!(stamp(&items, "A".into()), u32::MAX);
}
