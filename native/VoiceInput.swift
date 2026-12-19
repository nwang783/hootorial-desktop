import AVFoundation
import Speech

/// This optional path uses only the US English dictation assets on the Mac.
@MainActor
final class VoiceInput {
    private let emit: (String, Int, String) -> Void
    private var engine: AVAudioEngine?
    private var task: SFSpeechRecognitionTask?
    private var recognizer: SFSpeechRecognizer?
    private var delay: Task<Void, Never>?
    private(set) var id: Int?
    private var take = 0
    private var pending = ""
    private var prefix = ""

    init(emit: @escaping (String, Int, String) -> Void) {
        self.emit = emit
    }

    func start(_ id: Int) {
        stop()
        self.id = id
        Task {
            let permitted = await AVCaptureDevice.requestAccess(for: .audio)
            guard self.id == id else { return }
            guard permitted else { return fail("Allow microphone access in System Settings or type your question.") }
            let status = await withCheckedContinuation { continuation in
                SFSpeechRecognizer.requestAuthorization { continuation.resume(returning: $0) }
            }
            guard self.id == id else { return }
            guard status == .authorized else {
                return fail("Allow speech recognition in System Settings or type your question.")
            }
            recognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
            do {
                let audio = AVAudioEngine()
                try audio.inputNode.setVoiceProcessingEnabled(true)
                guard audio.inputNode.outputFormat(forBus: 0).channelCount > 0 else {
                    return fail("Connect a microphone or type your question.")
                }
                engine = audio
                guard beginRequest() else { return }
                audio.prepare()
                try audio.start()
                emit("listening", id, "")
            } catch {
                fail("The microphone could not start with echo cancellation. You can still type.")
            }
        }
    }

    private func beginRequest() -> Bool {
        guard let audio = engine, let recognizer, recognizer.supportsOnDeviceRecognition else {
            fail("US English on-device dictation is unavailable. You can still type.")
            return false
        }
        endRequest()
        let sequence = take
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = true
        request.taskHint = .dictation
        Self.attach(audio.inputNode, request)
        task = recognizer.recognitionTask(with: request) { [weak self] result, error in
            let text = result?.bestTranscription.formattedString ?? ""
            let final = result?.isFinal == true
            let code = (error as NSError?)?.code
            Task { @MainActor in
                guard let self, self.take == sequence, let id = self.id else { return }
                if let code {
                    if code == 1110 && (self.pending.isEmpty || !self.prefix.isEmpty) { _ = self.beginRequest() }
                    else { self.fail("Dictation stopped. Turn the microphone on again or type your question.") }
                } else if !text.isEmpty {
                    self.update(text, id, final)
                } else if final {
                    _ = self.beginRequest()
                }
            }
        }
        return true
    }

    // Audio taps run on the audio thread, outside the main actor.
    private nonisolated static func attach(_ input: AVAudioInputNode, _ request: SFSpeechAudioBufferRecognitionRequest) {
        input.installTap(onBus: 0, bufferSize: 1024, format: nil) { buffer, _ in
            request.append(buffer)
        }
    }

    private func update(_ text: String, _ id: Int, _ final: Bool) {
        if pending.isEmpty { emit("speech", id, "") }
        if pending != prefix + text { emit("partial", id, prefix + text) }
        pending = prefix + text
        delay?.cancel()
        let unfinished = text.range(of: #"(?i)\b(is|are|and|because|so|the|to|minus|plus|times|equals|over|divided by|but|if|then|um+|uh+|I think|let me think)[\s.?!…]*$"#,
                                    options: .regularExpression) != nil
        if final {
            // Dictation may stop for a pause before the student finishes the thought.
            prefix = pending + " "
            guard beginRequest() else { return }
        }
        delay = Task {
            // A final recognition result can still be the first half of a sentence.
            try? await Task.sleep(for: .milliseconds(unfinished ? 4000 : 1100))
            guard !Task.isCancelled, self.id == id else { return }
            emit("transcript", id, pending)
            pending = ""
            prefix = ""
            if !final { _ = beginRequest() }
        }
    }

    private func endRequest() {
        take += 1
        if let task {
            engine?.inputNode.removeTap(onBus: 0)
            task.cancel()
            self.task = nil
        }
    }

    private func fail(_ message: String) {
        guard let id else { return }
        stop()
        emit("inputError", id, message)
    }

    func stop() {
        id = nil
        pending = ""
        prefix = ""
        delay?.cancel()
        delay = nil
        engine?.stop()
        endRequest()
        engine = nil
        recognizer = nil
    }
}
