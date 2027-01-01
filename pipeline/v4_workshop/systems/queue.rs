#![forbid(unsafe_code)]
use std::collections::BTreeMap;

#[derive(Default)]
pub struct Pending(BTreeMap<(String,u64),u32>);
impl Pending {
    pub fn add(&mut self, tenant: &str, job: u64, delta: u32) -> bool {
        if tenant.is_empty() || delta == 0 { return false; }
        let key = (tenant.to_owned(),job);
        let current = self.0.get(&key).copied().unwrap_or(0);
        let Some(next) = current.checked_add(delta) else { return false; };
        self.0.insert(key,next);
        true
    }
    pub fn settle(&mut self, tenant: &str, job: u64) -> Option<u32> {
        self.0.remove(&(tenant.to_owned(),job))
    }
}
#[test]
fn once() {
    let mut p = Pending::default();
    assert!(p.add("first",1,3) && p.add("second",1,9));
    assert_eq!(p.settle("second",1),Some(9));
    assert_eq!(p.settle("second",1),None);
    assert_eq!(p.settle("first",1),Some(3));
}
#[test]
fn no_partial_mutation() {
    let mut p = Pending::default();
    assert!(p.add("x",3,u32::MAX));
    assert!(!p.add("x",3,2));
    assert_eq!(p.settle("x",3),Some(u32::MAX));
    assert!(!p.add("x",7,0));
}
