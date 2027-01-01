pub fn swap(slot: &mut Vec<u8>, frame: Vec<u8>) -> Vec<u8> {
    std::mem::replace(slot, frame)
}
#[test]
fn moves_both_allocations() {
    let mut slot = vec![1, 2, 3];
    let frame = vec![7; 8192];
    let (old, new) = (slot.as_ptr(), frame.as_ptr());
    let previous = swap(&mut slot, frame);
    assert_eq!(previous.as_ptr(), old);
    assert_eq!(slot.as_ptr(), new);
    assert_eq!(slot.len(), 8192);
}