# Build Hootorial on an Apple Silicon Mac

Use macOS 14 or later. For Pipecat, use macOS 15 or later. Install the Apple Command Line Tools, Node.js 24, npm and uv. The Tauri build also needs Rust and Cargo. Run these commands from the desktop project root. For contributor checks and the demo, start with [the pinned development environment](../CONTRIBUTING.md).

## Prepare a minimal packaging environment

Use the standalone CPython build from uv. The app copies this interpreter and its standard library. A Python installation that depends on a separate framework can fail after you move the app.

```sh
uv venv --managed-python --python 3.12.15 --seed .venv
uv pip install --python .venv/bin/python --no-deps -r scripts/requirements.txt
npm --prefix web ci
npm --prefix web run build
```

The base list pins the required packages. Use `--no-deps` to omit the optional PDF layout model. To use another prepared environment, set `HOOT_PYTHON` to its Python executable. The build uses only the selected environment.

## Run local development

Use the full [contributor environment](../CONTRIBUTING.md), the Firebase CLI and Java 21. Install LibreOffice for Word and PowerPoint support, including the native Office tests. See [material setup](material-search.md).

```sh
scripts/dev.sh --check
scripts/dev.sh
```

The first build can download dependencies and emulator binaries. The local demo uses no online inference. The debug host runs the checkout with the local Python environment. Always use the launcher to start its backend. See [Local development](../README.md).

## Build the app

Run the following command for the Tauri 2 host. Cargo needs access to its package registry for the first build. Use the generated `src-tauri/Cargo.lock` for subsequent builds.

```sh
scripts/package-mac.sh --tauri
```

If the Rust packages are unavailable, build the Swift WebKit host instead.

```sh
scripts/package-mac.sh
```

Both commands build `build/Hootorial.app`. Each successful build replaces the previous app. Both hosts use the same Svelte output, Python service and Swift media controls. Rebuild the web app after any change to the web source. The script checks the staged interpreter and the service with an empty guest profile. It verifies the local ad hoc signature before replacing the app.

## Optional Pipecat build

Install the speech packages in the dedicated environment. Add `--pipecat` to either build command. Omit `--tauri` to use WebKit.

```sh
uv pip install --python .venv/bin/python packaging -r engine/speech/requirements.txt
scripts/package-mac.sh --tauri --pipecat
```

The script copies the installed speech packages and their dependencies. It checks the imports without loading models. Click **Microphone** or **Speaker** in a session to prepare speech automatically. See [Local speech](voice.md). A base build supports Mac speech and typing.

## Check the local app

1. Open `build/Hootorial.app` in Finder. You can move this app to another folder. The app runs its own Python interpreter.
2. Start the class emulators and sign in with a test account. Select **Offline desk**. Check that the desk opens and saves a note. This check needs no provider key.
3. Check Mac speech, a camera and a selected window only if you want to grant the required permissions. Stop each source. Confirm that the Mac stops capture.
4. Quit the app. Check that the Python process from the bundle exits.

The desktop host exchanges JSON with one child process through private pipes. The app opens no port for that connection. It keeps server credentials and local settings out of the bundle. See [Providers](providers.md) for live trials and [Materials](materials.md) for the local account emulators. This build is for local use only.
