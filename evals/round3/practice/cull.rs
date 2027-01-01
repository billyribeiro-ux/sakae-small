pub fn visible(layers: &mut Vec<(u32, u8)>, min_alpha: u8) -> usize {
    let prior = layers.len();
    layers.retain(|&(_, a)| a >= min_alpha);
    prior - layers.len()
}
#[test]
fn stable_with_adjacent_losses() {
    let mut layers = vec![(7, 8), (4, 0), (5, 1), (3, 7)];
    assert_eq!(visible(&mut layers, 7), 2);
    assert_eq!(layers, [(7, 8), (3, 7)]);
    assert_eq!(visible(&mut layers, 0), 0);
}
