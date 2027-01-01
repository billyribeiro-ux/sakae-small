pub fn frame<'a>(input: &mut &'a [u8]) -> Option<&'a [u8]> {
    let (header, body) = input.split_first_chunk::<2>()?;
    let (packet, rest) = body.split_at_checked(usize::from(u16::from_be_bytes(*header)))?;
    *input = rest;
    Some(packet)
}

#[test]
fn commits_only_full_records() {
    let src = [0, 0, 0, 1, 99, 0, 2, 4];
    let mut buf = src.as_slice();
    assert_eq!(frame(&mut buf), Some(&src[..0]));
    let item = frame(&mut buf).unwrap();
    assert_eq!(item.as_ptr(), src[4..].as_ptr());
    assert_eq!(frame(&mut buf), None);
    assert_eq!(buf, &src[5..]);
}
