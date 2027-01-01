use dashmap::DashMap;

pub fn advance(cache: &DashMap<u16, u64>, id: u16) -> Option<u64> {
    cache.get_mut(&id).map(|mut slot| {
        let next = slot.value().saturating_add(1);
        *slot = next;
        next
    })
}

#[test]
fn no_insertion_or_wrap() {
    let frames = DashMap::new();
    assert_eq!(advance(&frames, 8), None);
    frames.insert(8, u64::MAX);
    assert_eq!(advance(&frames, 8), Some(u64::MAX));
}
