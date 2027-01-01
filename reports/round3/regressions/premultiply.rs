use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn tint(rgba: &[u8]) -> Vec<u8> {
    let mut result = Vec::with_capacity(rgba.len() / 4 * 4);
    for pixel in rgba.chunks_exact(4) {
        let a = u16::from(pixel[3]);
        for &v in &pixel[..3] {
            result.push(((u16::from(v) * a + 127) / 255) as u8)
        }
        result.push(pixel[3]);
    }
    result
}
#[test]
fn halfway_rounding_and_tail() {
    assert_eq!(tint(&[1, 2, 255, 128, 255]), [1, 1, 128, 128]);
    assert_eq!(tint(&[255, 255, 255, 0]), [0; 4]);
}