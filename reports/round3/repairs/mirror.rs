use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn flip(data: &[u8], width: usize) -> Vec<u8> {
    if width == 0 {
        return Vec::new();
    }
    let mut image = data.to_vec();
    for row in image.chunks_exact_mut(width) {
        row.reverse()
    }
    image
}
#[test]
fn full_rows_only() {
    let data = [0, 1, 2, 3, 4, 5, 6, 7];
    assert_eq!(flip(&data, 3), [2, 1, 0, 5, 4, 3, 6, 7]);
    assert!(flip(&data, 0).is_empty());
    for w in 1..=10 {
        assert_eq!(flip(&flip(&data, w), w), data)
    }
    assert_eq!(flip(&data, usize::MAX), data);
}
