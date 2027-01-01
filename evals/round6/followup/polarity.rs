use wasm_bindgen::prelude::wasm_bindgen;

#[wasm_bindgen]
pub fn zero_crossings(signal: &[i16]) -> Vec<u32> {
    let mut last = None;
    let mut edges = Vec::new();
    for (offset, &s) in signal.iter().enumerate() {
        if s == 0 { continue; }
        let negative = s < 0;
        if last.replace(negative).is_some_and(|earlier| earlier != negative) {
            edges.push(offset as u32);
        }
    }
    edges
}

#[test]
fn indices_include_the_silent_samples() {
    assert_eq!(zero_crossings(&[0, i16::MIN, 0, -1, 0, 1, -1, 0]), [5, 6]);
    assert!(zero_crossings(&[0, 0, 0]).is_empty());
}
