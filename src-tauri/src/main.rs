mod engine;
#[cfg(target_os = "macos")]
mod media;
mod scratchpad;

use engine::Engine;
use std::sync::Mutex;
use tauri::{
    webview::NewWindowResponse, Manager, RunEvent, State, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder, WindowEvent,
};

type Service = Mutex<Option<Engine>>;

#[tauri::command]
fn send(service: State<'_, Service>, line: String) -> Result<(), &'static str> {
    let service = service.lock().map_err(|_| "Local tutor unavailable.")?;
    service
        .as_ref()
        .ok_or("Local tutor unavailable.")?
        .send(line)
}

#[tauri::command]
fn media(window: WebviewWindow, channel: String, line: String) -> Result<(), &'static str> {
    #[cfg(target_os = "macos")]
    return media::dispatch(&window, channel, line);
    #[cfg(not(target_os = "macos"))]
    Err("Mac media controls are unavailable.")
}

/// Serve one generated block to a sandboxed frame. The page passes the source as hex in the
/// path. The policy gives scripts an opaque origin with no network, storage, forms or popups.
fn artifact(request: tauri::http::Request<Vec<u8>>) -> tauri::http::Response<Vec<u8>> {
    let hex = request.uri().path().trim_start_matches('/').as_bytes();
    // A development check script reports its results through this frame address.
    #[cfg(debug_assertions)]
    let (hex, log) = match hex.strip_prefix(b"log/") {
        Some(rest) => (rest, true),
        None => (hex, false),
    };
    let source: Option<Vec<u8>> = hex
        .chunks(2)
        .map(|pair| u8::from_str_radix(std::str::from_utf8(pair).ok()?, 16).ok())
        .collect();
    let mut body = include_bytes!("artifact.html").to_vec();
    let known = source.filter(|bytes| hex.len() % 2 == 0 && bytes.len() <= 32_768);
    let status = if known.is_some() { 200 } else { 400 };
    #[cfg(debug_assertions)]
    if let (true, Some(text)) = (log, &known) {
        eprintln!("{}", String::from_utf8_lossy(text));
    }
    body.extend(known.unwrap_or_default());
    tauri::http::Response::builder()
        .status(status)
        .header("Content-Type", "text/html; charset=utf-8")
        .header("Cache-Control", "no-store")
        .header("X-Content-Type-Options", "nosniff")
        .header(
            "Permissions-Policy",
            "camera=(), microphone=(), display-capture=(), geolocation=()",
        )
        .header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; \
             img-src data:; sandbox allow-scripts",
        )
        .body(body)
        .unwrap()
}

fn main() {
    tauri::Builder::default()
        .register_uri_scheme_protocol("hootframe", |_, request| artifact(request))
        .invoke_handler(tauri::generate_handler![
            send,
            media,
            scratchpad::scratchpad
        ])
        .setup(|app| {
            let runtime = app.path().resource_dir()?.join("runtime");
            let handle = app.handle().clone();
            let engine = Engine::start(&runtime, move |line| {
                if let Some(window) = handle.get_webview_window("main") {
                    // Pass text as data even if a provider sends quotes or JavaScript.
                    if let Ok(value) = serde_json::to_string(line) {
                        let _ = window.eval(format!("window.hootReceive?.(JSON.parse({value}))"));
                    }
                }
            });
            app.manage(Mutex::new(engine.ok()));

            let desk = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Hootorial")
                .inner_size(1250., 805.)
                .min_inner_size(980., 620.)
                .center()
                .incognito(true)
                // Let WebKit deliver dropped File objects to the chat, without filesystem access.
                .disable_drag_drop_handler()
                .on_navigation(|url| {
                    // Subframes may load only generated blocks, which carry their own sandbox.
                    url.scheme() == "hootframe"
                        || url.scheme() == "tauri"
                            && url.host_str() == Some("localhost")
                            && matches!(url.path(), "/" | "/index.html")
                })
                .on_new_window(|_, _| NewWindowResponse::Deny)
                .on_download(|_, _| false);
            // The sidebar starts under the traffic lights. The page marks its drag regions.
            #[cfg(target_os = "macos")]
            let desk = desk
                .title_bar_style(tauri::TitleBarStyle::Overlay)
                .hidden_title(true)
                .initialization_script(include_str!("../../native/window.js"));
            // Development builds can run a UI check script in the real webview.
            #[cfg(debug_assertions)]
            let desk = match std::env::var_os("HOOT_EVAL").map(std::fs::read_to_string) {
                Some(Ok(script)) => desk
                    .background_throttling(
                        tauri::utils::config::BackgroundThrottlingPolicy::Disabled,
                    )
                    .initialization_script(script),
                _ => desk,
            };
            desk.build()?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() == "scratchpad" {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    scratchpad::dismiss(window.app_handle());
                }
            } else if matches!(event, WindowEvent::Destroyed) {
                window.app_handle().exit(0);
            }
        })
        .build(tauri::generate_context!())
        .expect("Could not start Hootorial")
        .run(|app, event| {
            if matches!(event, RunEvent::Exit) {
                #[cfg(target_os = "macos")]
                media::stop();
                if let Ok(mut engine) = app.state::<Service>().lock() {
                    engine.take();
                }
            }
        });
}
