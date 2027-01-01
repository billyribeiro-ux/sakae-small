use wasm_bindgen::prelude::wasm_bindgen;

#[wasm_bindgen]
pub fn deltas(a: &[i16]) -> Vec<i32> {
    a.iter().zip(a.iter().skip(1))
        .map(|(&before, &after)| i32::from(after) - i32::from(before))
        .collect()
}

#[test]
fn full_span() {
    assert_eq!(deltas(&[i16::MIN, i16::MAX, i16::MIN]), [65535, -65535]);
    assert!(deltas(&[2]).is_empty());
}
