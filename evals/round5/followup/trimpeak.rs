use wasm_bindgen::prelude::wasm_bindgen;

#[wasm_bindgen]
pub fn envelope(samples: &[i16], size: u32) -> Vec<u16> {
    if size == 0 {
        return Vec::new();
    }
    // chunks includes the partial tail. No len + size - 1 overflow on wasm32.
    samples.chunks(size as usize)
        .map(|block| block.iter().copied().map(i16::unsigned_abs).max().unwrap_or(0))
        .collect()
}

#[test]
fn signed_floor_and_partial_last_block() {
    assert_eq!(envelope(&[0, i16::MIN, -1], 2), [32768, 1]);
    assert_eq!(envelope(&[-3, 5, -9], u32::MAX), [9]);
    assert!(envelope(&[1], 0).is_empty());
    assert!(envelope(&[], 1).is_empty());
}
