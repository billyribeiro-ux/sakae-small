#![forbid(unsafe_code)]
#[derive(Debug, PartialEq)]
pub struct Layout {
    pub pitch: u32,
    pub bytes: usize,
}
/// RGBA8 staging for a texture copy with 256-byte row alignment.
pub fn layout(width: u32, height: u32, limit: usize) -> Option<Layout> {
    if width == 0 || height == 0 { return None; }
    let pitch = width.checked_mul(4)?.checked_add(255)? & !255;
    let bytes = (pitch as usize).checked_mul(height as usize)?;
    (bytes <= limit).then_some(Layout { pitch, bytes })
}
#[test]
fn alignment() {
    assert_eq!(layout(65,2,1024),Some(Layout{pitch:512,bytes:1024}));
    assert_eq!(layout(64,1,256),Some(Layout{pitch:256,bytes:256}));
}
#[test]
fn bounds() {
    assert_eq!(layout(1,2,511),None);
    assert_eq!(layout(u32::MAX,1,usize::MAX),None);
    assert_eq!(layout(8,0,4096),None);
}
