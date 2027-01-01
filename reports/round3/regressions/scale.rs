pub fn bytes(w: u32, h: u32, stride: u32) -> Option<u32> {
    if w == 0 || h == 0 {
        return Some(0);
    }
    let last = w.checked_mul(4)?;
    if stride < last {
        return None;
    }
    (h - 1).checked_mul(stride)?.checked_add(last)
}
#[test]
fn compare_with_wide_arithmetic() {
    for w in [0, 1, 2, 1 << 30, u32::MAX] {
        for h in [0, 1, 2, 100, u32::MAX] {
            for s in [0, 3, 4, 100, u32::MAX - 4, u32::MAX] {
                let row = u64::from(w) * 4;
                let expected = if w == 0 || h == 0 {
                    Some(0)
                } else if u64::from(s) < row {
                    None
                } else {
                    u32::try_from(u128::from(s) * u128::from(h - 1) + u128::from(row)).ok()
                };
                assert_eq!(bytes(w, h, s), expected);
            }
        }
    }
}