import Foundation

/// One process and two private pipes per window. Keep pipe I/O off the UI thread.
final class Engine {
    private let child = Process()
    private let input = Pipe()
    private let writes = DispatchQueue(label: "Hootorial.input")
    private let capacity = DispatchSemaphore(value: 32)
    private let receive: (String) -> Void
    private static let limit = 32 * 1024 * 1024
    private static let failure = #"{"type":"error","message":"The local tutor stopped. Reopen Hootorial."}"#

    init(receive: @escaping (String) -> Void) {
        self.receive = receive
    }

    func start(in root: URL) throws {
        let output = Pipe()
        child.executableURL = root.appendingPathComponent("bin/python3.12")
        child.currentDirectoryURL = root
        child.arguments = ["-E", "-s", "-B", "-u", "-m", "engine.main"]
        let allowed = ["HOME", "TMPDIR", "LANG", "OPENAI_API_KEY", "HOOT_DECISIONS_KEY",
                       "HOOT_TUTOR_MODEL", "HOOT_ENABLE_PLAN"]
        var env = ProcessInfo.processInfo.environment.filter { allowed.contains($0.key) }
        env["PATH"] = "/usr/bin:/bin"
        env["PYMUPDF_SUGGEST_LAYOUT_ANALYZER"] = "0"
        child.environment = env
        child.standardInput = input
        child.standardOutput = output
        child.standardError = FileHandle.nullDevice
        try child.run()
        DispatchQueue.global(qos: .userInitiated).async {
            self.read(output.fileHandleForReading)
            self.receive(Self.failure)
        }
    }

    private func read(_ handle: FileHandle) {
        var pending = Data()
        while true {
            let bytes = handle.availableData
            if bytes.isEmpty { return }
            var start = bytes.startIndex
            for end in bytes.indices where bytes[end] == 10 {
                pending.append(bytes[start..<end])
                guard pending.count <= Self.limit else { child.terminate(); return }
                if pending.first == 123, let line = String(data: pending, encoding: .utf8) {
                    receive(line)
                }
                pending.removeAll(keepingCapacity: false)
                start = end + 1
            }
            pending.append(bytes[start...])
            guard pending.count <= Self.limit else { child.terminate(); return }
        }
    }

    func send(_ line: String) {
        guard child.isRunning else { return receive(Self.failure) }
        guard line.utf8.count <= Self.limit, !line.utf8.contains(10), !line.utf8.contains(13),
              capacity.wait(timeout: .now()) == .success else {
            return receive(#"{"type":"error","message":"The request is too large or the tutor is busy."}"#)
        }
        writes.async {
            defer { self.capacity.signal() }
            do { try self.input.fileHandleForWriting.write(contentsOf: Data((line + "\n").utf8)) }
            catch { self.receive(Self.failure) }
        }
    }

    func stop() {
        guard child.isRunning else { return }
        writes.async { try? self.input.fileHandleForWriting.close() }
        for _ in 0..<125 where child.isRunning { usleep(10_000) }
        if child.isRunning { child.terminate() }
        for _ in 0..<20 where child.isRunning { usleep(10_000) }
        if child.isRunning { kill(child.processIdentifier, SIGKILL) }
    }
}
