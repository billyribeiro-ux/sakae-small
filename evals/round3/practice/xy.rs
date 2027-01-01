use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn extent(points: &[i16]) -> Vec<i16> {
    let mut pairs = points.chunks_exact(2);
    let Some(first) = pairs.next() else {
        return Vec::new();
    };
    let (mut x0, mut y0, mut x1, mut y1) = (first[0], first[1], first[0], first[1]);
    for p in pairs {
        x0 = x0.min(p[0]);
        y0 = y0.min(p[1]);
        x1 = x1.max(p[0]);
        y1 = y1.max(p[1]);
    }
    vec![x0, y0, x1, y1]
}
#[test]
fn signed_pairs_only() {
    assert_eq!(extent(&[-9, 4, -3, 9, 40]), [-9, 4, -3, 9]);
    assert_eq!(extent(&[0, 0]), [0, 0, 0, 0]);
    assert!(extent(&[4]).is_empty());
}
