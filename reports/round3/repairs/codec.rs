pub async fn pixels(raw: Vec<u8>) -> Result<usize, usize> {
    let triples = raw.chunks_exact(3);
    match triples.remainder().len() {
        0 => Ok(triples.len()),
        tail => Err(tail),
    }
}
#[tokio::test]
async fn counts_incomplete_tail() {
    for n in 0..=128 {
        let wanted = if n % 3 == 0 { Ok(n / 3) } else { Err(n % 3) };
        assert_eq!(pixels(vec![255; n]).await, wanted);
    }
}
