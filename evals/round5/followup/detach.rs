use dashmap::DashMap;

pub fn detach(m: &DashMap<String, Vec<u8>>, key: &str, expected: &[u8]) -> Option<Vec<u8>> {
    m.remove_if(key, |_, bytes| bytes.as_slice() == expected)
        .map(|(_, original)| original)
}

#[test]
fn mismatch_preserves_the_same_allocation() {
    let bytes = vec![1, 2, 3];
    let ptr = bytes.as_ptr();
    let buffers = DashMap::new();
    buffers.insert(String::from("preview"), bytes);
    assert!(detach(&buffers, "preview", &[1]).is_none());
    let result = detach(&buffers, "preview", &[1, 2, 3]).unwrap();
    assert_eq!(ptr, result.as_ptr());
    assert!(buffers.is_empty());
}
