use wasm_bindgen::prelude::wasm_bindgen;

#[wasm_bindgen]
pub fn mono(stereo: &[i16]) -> Vec<i16> {
    let mut out = Vec::with_capacity(stereo.len() / 2);
    for &[left, right] in stereo.as_chunks::<2>().0 {
        let sum = i32::from(left) + i32::from(right);
        out.push((sum / 2) as i16);
    }
    out
}

#[test]
fn truncates_toward_zero_and_discards_short_tail() {
    assert_eq!(mono(&[-3,0,32767,32767,9]), [-1,32767]);
}
