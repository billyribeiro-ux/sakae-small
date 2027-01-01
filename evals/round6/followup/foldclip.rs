use std::ops::Range;

pub fn clip_span(start: i64, end: i64, limit: i64) -> Option<Range<i64>> {
    let span = start.max(0)..end.min(limit);
    (!span.is_empty()).then_some(span)
}

#[test]
fn clips_without_subtraction() {
    assert_eq!(clip_span(i64::MIN, i64::MAX, 8), Some(0..8));
    assert_eq!(clip_span(-7, 0, 8), None);
    assert_eq!(clip_span(2, -3, 8), None);
    assert_eq!(clip_span(-9, 1, -8), None);
}
