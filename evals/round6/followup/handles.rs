pub fn split_asset(s: &str) -> Option<(&str, &str)> {
    let (key, field) = s.rsplit_once('#')?;
    if key.is_empty() || field.is_empty() { None } else { Some((key, field)) }
}

#[test]
fn keeps_previous_marks_and_whitespace() {
    assert_eq!(split_asset(" 猫##ℓ "), Some((" 猫#", "ℓ ")));
    for key in ["", "abc#", "#abc", "a＃b"] {
        assert_eq!(split_asset(key), None);
    }
}
