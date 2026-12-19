//! Keep the Swift ABI and WKWebView reference on the main thread.
use std::ffi::{c_char, c_void, CString};
use tauri::WebviewWindow;

unsafe extern "C" {
    fn hoot_media(view: *mut c_void, channel: *const c_char, line: *const c_char);
    fn hoot_stop_media();
}

pub fn dispatch(window: &WebviewWindow, channel: String, line: String) -> Result<(), &'static str> {
    if !matches!(channel.as_str(), "voice" | "windowShare") || line.len() > 32_768 {
        return Err("Invalid media request.");
    }
    let channel = CString::new(channel).unwrap();
    let line = CString::new(line).map_err(|_| "Invalid message.")?;
    window
        .with_webview(move |platform| {
            // Tauri owns this view. Swift retains only a weak reference after this call.
            unsafe { hoot_media(platform.inner().cast(), channel.as_ptr(), line.as_ptr()) }
        })
        .map_err(|_| "Cannot reach the media controls.")
}

pub fn stop() {
    // Invoked from the main event loop before exit.
    unsafe { hoot_stop_media() }
}
