// Exercise the actual Rust pipes with the staged interpreter, without Tauri or a network.
#[path = "../src-tauri/src/engine.rs"]
mod engine;

use engine::Engine;
use std::path::PathBuf;
use std::sync::mpsc;
use std::time::Duration;

#[test]
fn guest_session_and_shutdown() {
    let runtime = PathBuf::from(
        std::env::var_os("HOOT_TEST_RUNTIME").expect("Use scripts/package-mac.sh --check"),
    );
    let (tx, rx) = mpsc::channel();
    let engine = Engine::start(&runtime, move |line| {
        let _ = tx.send(line.to_string());
    })
    .unwrap();
    let exchange = |request: &str, expected: &str| {
        engine.send(request.to_owned()).unwrap();
        for _ in 0..8 {
            let line = rx
                .recv_timeout(Duration::from_secs(10))
                .expect("No reply from the guest service");
            assert!(
                !line.contains(r#""type":"error""#),
                "Guest service reported an error"
            );
            if line.contains(expected) {
                return line;
            }
        }
        panic!("Missing reply {expected}");
    };
    let status = exchange(r#"{"type":"hello"}"#, r#""type":"providers""#);
    assert!(status.contains(r#""developer":false"#));
    assert!(status.contains(r#""connected":false"#));
    let files = exchange(
        r#"{"type":"library","op":"list","requestId":"files"}"#,
        r#""requestId":"files""#,
    );
    assert!(files.contains(r#""items":[]"#));
    assert!(engine.send("{}\n{}".to_string()).is_err());
    let started = exchange(r#"{"type":"start","mode":"local"}"#, r#""type":"started""#);
    assert!(started.contains(r#""mode":"local""#));
    exchange(r#"{"type":"pause"}"#, r#""status":"paused""#);
    exchange(r#"{"type":"resume"}"#, r#""status":"ready""#);
    exchange(r#"{"type":"end"}"#, r#""type":"end""#);
    drop(engine);
    // Once the child exits the reader closes its channel, even if the UI has gone.
    while let Ok(line) = rx.recv_timeout(Duration::from_secs(3)) {
        assert!(!line.contains(r#""type":"reply""#));
    }
    assert_eq!(rx.try_recv(), Err(mpsc::TryRecvError::Disconnected));
}
