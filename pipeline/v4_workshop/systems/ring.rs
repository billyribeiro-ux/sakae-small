#![forbid(unsafe_code)]
use std::collections::VecDeque;

pub struct Trail {
    capacity: usize,
    samples: VecDeque<(u64, [f32; 2])>,
}
impl Trail {
    pub fn new(capacity: usize) -> Self {
        Self { capacity, samples: VecDeque::new() }
    }
    pub fn push(&mut self, time: u64, xy: [f32; 2]) -> bool {
        if self.capacity == 0 || !xy.iter().all(|x| x.is_finite()) { return false; }
        if self.samples.back().is_some_and(|p| time <= p.0) { return false; }
        if self.samples.len() == self.capacity { self.samples.pop_front(); }
        self.samples.push_back((time, xy));
        true
    }
    pub fn points(&self) -> impl Iterator<Item = (u64, [f32; 2])> + '_ {
        self.samples.iter().copied()
    }
}
#[test]
fn chronology() {
    let mut t = Trail::new(1);
    assert!(t.push(9,[2.,3.]));
    assert!(!t.push(9,[7.,8.]));
    assert!(!t.push(12,[f32::NAN,4.]));
    assert_eq!(t.points().next(), Some((9,[2.,3.])));
}
#[test]
fn retain_newest() {
    let mut t = Trail::new(2);
    for n in 0..4 { assert!(t.push(n,[1.,0.])); }
    assert_eq!(t.points().map(|p|p.0).collect::<Vec<_>>(), [2,3]);
    assert!(!Trail::new(0).push(0,[0.,0.]));
}
