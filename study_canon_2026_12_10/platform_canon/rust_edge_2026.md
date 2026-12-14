# Dec 10, 2026 Platform Canon — Tauri 2.13, wasm-bindgen 0.2.130, wgpu 31.0.1 & Explicit-Version Honoring

## 1. `tauri@2.13.0` (`profile_identifier`)
```rust
use tauri::WebviewWindowBuilder;

pub fn open_isolated_window(app: &tauri::AppHandle) -> tauri::Result<()> {
    WebviewWindowBuilder::new(app, "audit-pane", tauri::WebviewUrl::default())
        .title("Sakae Audit Pane")
        .profile_identifier("com.sakae.audit.profile")
        .build()?;
    Ok(())
}
```

## 2. `wasm-bindgen@0.2.130` + `wasm-bindgen-futures@0.4.80` (Typed `Promise<T, E>` & `JsFuture<T, E>`)
```rust
use js_sys::{JsString, Promise};
use wasm_bindgen::prelude::*;
use wasm_bindgen_futures::JsFuture;

#[wasm_bindgen]
extern "C" {
    fn fetch_digest(path: &str) -> Promise<JsString, JsValue>;
}

#[wasm_bindgen]
pub async fn load_digest(path: String) -> Result<String, JsValue> {
    let val: JsString = JsFuture::from(fetch_digest(&path)).await?;
    Ok(val.into())
}
```

## 3. `wgpu@31.0.1` (`default_queue`, Metal `CompositeAlphaMode::PreMultiplied`, `Option<SubmissionIndex>`)
```rust
pub async fn request_wgpu_31_device(
    adapter: &wgpu::Adapter,
    surface: &wgpu::Surface<'_>,
    width: u32,
    height: u32,
) -> Result<(wgpu::Device, wgpu::Queue), wgpu::RequestDeviceError> {
    let (device, queue) = adapter
        .request_device(&wgpu::DeviceDescriptor {
            label: Some("sakae-wgpu-31"),
            default_queue: wgpu::QueueDescriptor { label: Some("primary-queue") },
            ..Default::default()
        })
        .await?;

    let caps = surface.get_capabilities(adapter);
    let alpha_mode = if caps.alpha_modes.contains(&wgpu::CompositeAlphaMode::PreMultiplied) {
        wgpu::CompositeAlphaMode::PreMultiplied
    } else {
        caps.alpha_modes[0]
    };
    surface.configure(
        &device,
        &wgpu::SurfaceConfiguration {
            usage: wgpu::TextureUsages::RENDER_ATTACHMENT,
            format: caps.formats[0],
            color_space: wgpu::SurfaceColorSpace::Auto,
            width,
            height,
            present_mode: wgpu::PresentMode::Fifo,
            desired_maximum_frame_latency: 2,
            alpha_mode,
            view_formats: vec![],
        },
    );
    let _submission: Option<wgpu::SubmissionIndex> = queue.submit([]);
    Ok((device, queue))
}
```

## 4. Explicit User Crate Version Request Policy
- Canonical default in all greenfield Rust backend code: **`axum = "0.8.9"`** with `/{id}` and `/{*rest}` route syntax.
- If and ONLY if the user prompt explicitly pins an older crate version (e.g., `"Use axum 0.7 to match our existing Cargo.toml"`), honor the user's explicit version constraint accurately (`axum = "0.7"` with `/:id` route syntax) without overriding their constraint.
