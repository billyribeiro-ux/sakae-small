#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn sakae_wasm_smoke(a: u32, b: u32) -> u32 {
    a.wrapping_add(b)
}
