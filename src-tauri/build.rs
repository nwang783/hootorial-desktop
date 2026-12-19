use std::{env, fs, path::PathBuf, process::Command};

// Tauri runs this script for web asset changes too. Avoid recreating the
// Swift module cache in debug builds when only the frontend has changed.
fn media_is_current(library: &std::path::Path) -> std::io::Result<bool> {
    let built = library.metadata()?.modified()?;
    for input in ["../native", "../scripts/compile-swift.sh"] {
        if fs::metadata(input)?.modified()? >= built {
            return Ok(false);
        }
    }
    for file in fs::read_dir("../native")? {
        if file?.metadata()?.modified()? >= built {
            return Ok(false);
        }
    }
    Ok(true)
}

fn main() {
    println!("cargo:rerun-if-changed=../web/dist");
    let commands = tauri_build::AppManifest::new().commands(&["send", "media", "scratchpad"]);
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(commands)).unwrap();

    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rerun-if-changed=../native");
        println!("cargo:rerun-if-changed=../scripts/compile-swift.sh");
        let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
        let library = out.join("libhoot_media.a");
        let debug = env::var("PROFILE").as_deref() == Ok("debug");
        if !debug || !media_is_current(&library).unwrap_or(false) {
            let result = Command::new("../scripts/compile-swift.sh")
                .arg("library")
                .arg(&library)
                .status()
                .unwrap();
            assert!(result.success(), "Cannot compile the Mac media controls.");
        }
        let sdk = Command::new("xcrun")
            .arg("--show-sdk-path")
            .output()
            .unwrap();
        assert!(sdk.status.success(), "Cannot locate the macOS SDK.");
        let sdk_path = String::from_utf8(sdk.stdout).unwrap();
        println!(
            "cargo:rustc-link-search=native={}/usr/lib/swift",
            sdk_path.trim()
        );
        println!("cargo:rustc-link-search=native={}", out.display());
        println!("cargo:rustc-link-lib=static=hoot_media");
    }
}
