pub fn redo(stack: &mut Vec<(u64, String)>, id: u64) -> Option<String> {
    stack.pop_if(|(revision, _)| *revision == id).map(|(_, payload)| payload)
}

#[test]
fn mismatch_preserves_history() {
    let mut history = vec![(4, "first".into()), (5, "last".into())];
    assert_eq!(redo(&mut history, 4), None);
    assert_eq!(redo(&mut history, 5).as_deref(), Some("last"));
    assert_eq!(redo(&mut history, 4).as_deref(), Some("first"));
}
