#![forbid(unsafe_code)]

#[derive(Default)]
pub struct Frames {
    generation: u64,
    pending: Option<u64>,
    presented: Option<String>,
}
impl Frames {
    pub fn request(&mut self) -> Option<u64> {
        self.generation = self.generation.checked_add(1)?;
        self.pending = Some(self.generation);
        self.pending
    }
    pub fn cancel(&mut self) { self.pending = None; }
    pub fn present(&mut self, ticket: u64, payload: String) -> bool {
        if self.pending != Some(ticket) { return false; }
        self.presented = Some(payload);
        self.pending = None;
        true
    }
    pub fn current(&self) -> Option<&str> { self.presented.as_deref() }
}
#[test]
fn reverse_completion() {
    let mut f = Frames::default();
    assert_eq!(f.request(),Some(1));
    assert_eq!(f.request(),Some(2));
    assert!(!f.present(1,"old".into()));
    assert!(f.present(2,"new".into()));
    assert!(!f.present(2,"duplicate".into()));
    assert_eq!(f.current(),Some("new"));
}
#[test]
fn cancellation() {
    let mut f = Frames::default();
    let _ = f.request();
    f.cancel();
    assert!(!f.present(1,"cancelled".into()));
    assert_eq!(f.current(),None);
}
