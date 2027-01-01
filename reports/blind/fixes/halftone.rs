use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn ink(input: &[u8], threshold: u8) -> Vec<u8> {
    input
        .chunks(8)
        .map(|row| {
            row.iter().enumerate().fold(0u8, |bits, (i, &value)| {
                bits | (u8::from(value >= threshold) << (7 - i))
            })
        })
        .collect()
}

#[test]
fn pads_low_end_only() {
    assert_eq!(ink(&[1, 0, 1, 0, 0, 0, 0, 1, 1], 1), [161, 128]);
    assert_eq!(ink(&[0; 7], 0), [254]);
    assert!(ink(&[], 0).is_empty());
}
