//! Half-open spans of adjacent foreground pixels.
pub fn regions(values: &[u16]) -> Vec<(usize, usize)> {
    let mut starts = None;
    let mut spans = Vec::new();
    for (index, &intensity) in values.iter().enumerate() {
        match (starts, intensity) {
            (Some(lo), 0) => {
                spans.push((lo, index));
                starts = None;
            }
            (None, 1..) => starts = Some(index),
            _ => {}
        }
    }
    if let Some(lo) = starts {
        spans.push((lo, values.len()));
    }
    spans
}

#[test]
fn adjacent_unequal_levels_share_a_run() {
    assert_eq!(regions(&[0,5,10,0,8]), [(1,3),(4,5)]);
}
