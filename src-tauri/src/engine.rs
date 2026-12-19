//! Private newline-delimited JSON. No listener, arbitrary paths or shell commands.
use std::io::{self, BufRead, BufReader, Read, Write};
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{self, SyncSender};
use std::thread;
use std::time::Duration;

const LIMIT: usize = 32 * 1024 * 1024;
const STOPPED: &str =
    r#"{"type":"error","fatal":true,"message":"The local tutor stopped. Reopen Hootorial."}"#;

pub struct Engine {
    child: Child,
    input: Option<SyncSender<String>>,
}

impl Engine {
    pub fn start(root: &Path, receive: impl Fn(&str) + Send + 'static) -> io::Result<Self> {
        // Only the development host can run the checkout instead of a bundled runtime.
        #[cfg(debug_assertions)]
        let dev = std::env::var("HOOT_LOCAL_DEV").unwrap_or_default();
        #[cfg(not(debug_assertions))]
        let dev = String::new();
        let online = dev == "chatgpt";
        let dev = dev == "1" || online;
        let root = if dev {
            Path::new(option_env!("CARGO_MANIFEST_DIR").unwrap())
                .parent()
                .unwrap()
        } else {
            root
        };
        let mut process = Command::new(root.join(if dev {
            ".venv/bin/python3.12"
        } else {
            "bin/python3.12"
        }));
        process
            .current_dir(root)
            .args(["-E", "-s", "-B", "-u", "-m", "engine.main"]);
        process
            .env_clear()
            .env("PATH", "/usr/bin:/bin")
            .env("PYMUPDF_SUGGEST_LAYOUT_ANALYZER", "0");
        if online {
            process
                .env("HOOT_ENABLE_PLAN", "1")
                .env("HOOT_DECISIONS_URL", "http://127.0.0.1:8787");
        } else if dev {
            process.env("HOOT_LOCAL_DEV", "1");
            if std::env::var_os("HOOT_CHECK").is_some() {
                process.env("HOOT_CHECK", "1");
            }
        }
        for name in [
            "HOME",
            "TMPDIR",
            "LANG",
            "OPENAI_API_KEY",
            "HOOT_DECISIONS_KEY",
            "HOOT_TUTOR_MODEL",
            "HOOT_REASONING_EFFORT",
            "HOOT_ENABLE_PLAN",
            "HOOT_DECISIONS_URL",
            "HOOT_MATERIALS_URL",
        ] {
            if dev && (name.starts_with("HOOT_") || name == "OPENAI_API_KEY") {
                continue;
            }
            if let Some(value) = std::env::var_os(name) {
                process.env(name, value);
            }
        }
        let mut child = process
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()?;
        let mut input = child.stdin.take().unwrap();
        let mut output = BufReader::new(child.stdout.take().unwrap());
        let (tx, rx) = mpsc::sync_channel::<String>(32);
        thread::spawn(move || {
            for line in rx {
                if writeln!(input, "{line}").is_err() {
                    break;
                }
            }
        });
        thread::spawn(move || {
            let mut line = String::new();
            loop {
                line.clear();
                let mut bounded = output.by_ref().take(LIMIT as u64 + 1);
                if bounded.read_line(&mut line).is_err() || !line.ends_with('\n') {
                    break;
                }
                if line.starts_with('{') {
                    receive(line.trim_end())
                }
            }
            receive(STOPPED);
        });
        Ok(Self {
            child,
            input: Some(tx),
        })
    }

    pub fn send(&self, line: String) -> Result<(), &'static str> {
        if line.len() > LIMIT || line.contains(['\n', '\r']) {
            return Err("Invalid message.");
        }
        self.input
            .as_ref()
            .unwrap()
            .try_send(line)
            .map_err(|_| "Local tutor unavailable.")
    }
}

impl Drop for Engine {
    fn drop(&mut self) {
        // EOF lets Python close the session and finish the last metrics write.
        self.input.take();
        for _ in 0..125 {
            if matches!(self.child.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(Duration::from_millis(10));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
