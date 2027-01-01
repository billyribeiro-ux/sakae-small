pub fn prefix(s: &str, budget: usize) -> &str {
    &s[..s.floor_char_boundary(budget)]
}

#[test]
fn never_returns_part_of_a_character() {
    let title = "A蝶⭐";
    for (budget, want) in [(0, ""), (1, "A"), (3, "A"), (4, "A蝶"), (usize::MAX, title)] {
        assert_eq!(prefix(title, budget), want);
    }
}
