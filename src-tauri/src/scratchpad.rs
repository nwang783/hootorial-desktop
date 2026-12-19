//! A separate, unprivileged view of the latest scratchpad revision.
use tauri::{
    webview::NewWindowResponse, AppHandle, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
};

pub fn dismiss(app: &AppHandle) {
    if let Some(desk) = app.get_webview_window("main") {
        let _ = desk.eval("window.dispatchEvent(new Event('hoot-pad-dismiss'))");
    }
}

#[cfg(target_os = "macos")]
fn layout(pad: &WebviewWindow, action: &str) -> tauri::Result<()> {
    unsafe extern "C" {
        fn hoot_pad_layout(view: *mut std::ffi::c_void, mode: i32);
    }
    let mode = match action {
        "collapse" => 1,
        "enlarge" => 2,
        "restore" => 3,
        "close" => 4,
        _ => 0,
    };
    pad.with_webview(move |view| unsafe { hoot_pad_layout(view.inner().cast(), mode) })
}

#[cfg(not(target_os = "macos"))]
fn layout(_: &WebviewWindow, _: &str) -> tauri::Result<()> {
    Ok(())
}

fn open(app: &AppHandle) -> tauri::Result<()> {
    if app.get_webview_window("scratchpad").is_some() {
        return Ok(());
    }
    let pad = WebviewWindowBuilder::new(app, "scratchpad", WebviewUrl::App("index.html".into()))
        .title("Hootorial Scratchpad")
        .inner_size(416., 346.)
        .visible(false)
        .focused(false)
        .always_on_top(true)
        .background_throttling(tauri::utils::config::BackgroundThrottlingPolicy::Disabled)
        .accept_first_mouse(true)
        .incognito(true)
        .initialization_script("window.__HOOT_PAD__ = true")
        .on_navigation(|url| {
            url.scheme() == "hootframe"
                || (url.scheme() == "tauri"
                    && url.host_str() == Some("localhost")
                    && matches!(url.path(), "/" | "/index.html"))
        })
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .on_download(|_, _| false);
    #[cfg(target_os = "macos")]
    let pad = pad
        .title_bar_style(tauri::TitleBarStyle::Overlay)
        .hidden_title(true);
    #[cfg(debug_assertions)]
    let pad = match std::env::var_os("HOOT_EVAL").map(std::fs::read_to_string) {
        Some(Ok(script)) => pad.initialization_script(script),
        _ => pad,
    };
    // Reveal the native window before waiting for the first WebKit layout.
    // The desk may already be covered by the browser at this point.
    layout(&pad.build()?, "open")
}

#[tauri::command]
pub fn scratchpad(
    window: WebviewWindow,
    action: String,
    page: Option<String>,
) -> Result<(), String> {
    let app = window.app_handle();
    let result = match (window.label(), action.as_str()) {
        ("main", "open") => open(app),
        ("main", "close") => app.get_webview_window("scratchpad").map_or(Ok(()), |pad| {
            layout(&pad, "close")?;
            pad.destroy()
        }),
        ("main", "update") => {
            let Some(pad) = app.get_webview_window("scratchpad") else {
                return Ok(());
            };
            let page = page.ok_or("Missing page")?;
            if page.len() > 2 * 1024 * 1024 {
                return Err("Page too large".into());
            }
            let json = serde_json::to_string(&page).map_err(|_| "Invalid page")?;
            pad.eval(format!("window.hootPage?.(JSON.parse({json}))"))
        }
        ("scratchpad", "ready") => app
            .get_webview_window("main")
            .ok_or("Desk closed")?
            .eval("window.dispatchEvent(new Event('hoot-pad-ready'))"),
        ("scratchpad", "dismiss") => {
            dismiss(app);
            Ok(())
        }
        ("scratchpad", "collapse" | "enlarge" | "restore") => layout(&window, &action),
        _ => return Err("Invalid scratchpad action".into()),
    };
    result.map_err(|_| "Cannot update the scratchpad".into())
}
