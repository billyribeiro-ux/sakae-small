pub fn crop(name: &str, limit: usize) -> &str {
    &name[..name.floor_char_boundary(limit)]
}
#[test]
fn scalar_boundaries() {
    let text = "a🪸星";
    for n in 0..=text.len() + 1 {
        let part = crop(text, n);
        assert!(part.len() <= n);
        assert_eq!(part.as_ptr(), text.as_ptr());
        assert!(
            text[part.len()..]
                .chars()
                .next()
                .is_none_or(|ch| part.len() + ch.len_utf8() > n)
        );
    }
    assert_eq!(crop(text, usize::MAX), text);
}