use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn runs(depth: &[i16], cutoff: i16) -> Vec<u32> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < depth.len() {
        let start = i;
        while i < depth.len() && depth[i] != i16::MIN && depth[i] < cutoff {
            i += 1;
        }
        if i > start {
            out.extend([start as u32, (i - start) as u32]);
        }
        if i < depth.len() {
            i += 1;
        }
    }
    out
}

#[test]
fn discontinuities_and_equality() {
    assert_eq!(runs(&[-1, 0, i16::MIN, 0, 1, 0], 1), [0, 2, 3, 1, 5, 1]);
    assert!(runs(&[i16::MIN; 3], 1).is_empty());
}
