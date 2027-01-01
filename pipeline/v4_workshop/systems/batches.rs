#![forbid(unsafe_code)]

/// Pack contiguous glyph indices without splitting an extended grapheme cluster.
/// The input contains one pre-shaped glyph count per cluster.
pub fn pack(counts: &[usize], capacity: usize) -> Option<Vec<std::ops::Range<usize>>> {
    let mut batches = Vec::new();
    let (mut start, mut used) = (0, 0usize);
    for (idx, &count) in counts.iter().enumerate() {
        if count > capacity { return None; }
        if count > capacity - used {
            batches.push(start..idx);
            start = idx;
            used = 0;
        }
        used += count;
    }
    if start < counts.len() { batches.push(start..counts.len()); }
    Some(batches)
}
#[test]
fn boundary() {
    assert_eq!(pack(&[2, 2, 1], 4), Some(vec![0..2, 2..3]));
    assert_eq!(pack(&[usize::MAX, 1], usize::MAX), Some(vec![0..1, 1..2]));
}
#[test]
fn empty() {
    assert_eq!(pack(&[], 0), Some(vec![]));
    assert_eq!(pack(&[1], 0), None);
}
