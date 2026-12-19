import AVFoundation
import Speech

/// Own one utterance. The web client keeps the remaining queue and can flush it.
@MainActor
final class Voice: NSObject, @preconcurrency AVSpeechSynthesizerDelegate {
    private let send: (String) -> Void
    private let synth = AVSpeechSynthesizer()
    private var current: AVSpeechUtterance?
    private var playID = 0
    private lazy var dictation = VoiceInput { [weak self] type, id, text in
        self?.emit(type, id, text)
    }

    init(send: @escaping (String) -> Void) {
        self.send = send
        super.init()
        synth.delegate = self
    }

    private func emit(_ type: String, _ id: Int, _ text: String = "") {
        let event: [String: Any] = ["type": "voice." + type, "id": id, "text": text]
        if let data = try? JSONSerialization.data(withJSONObject: event) {
            send(String(decoding: data, as: UTF8.self))
        }
    }

    func receive(_ message: String) {
        guard let event = try? JSONSerialization.jsonObject(with: Data(message.utf8)) as? [String: Any],
              let id = event["id"] as? Int else { return }
        switch event["type"] as? String {
        case "voice.check":
            let voice = AVSpeechSynthesisVoice(language: "en-US")
            let support = SFSpeechRecognizer(locale: Locale(identifier: "en-US"))?.supportsOnDeviceRecognition
            if let voice {
                let desc = support == true ? "On-device dictation" : "Dictation unavailable"
                emit("ready", id, "\(desc) · \(voice.name)")
            } else {
                emit("failed", id, "Install a US English voice in System Settings. You can still type.")
            }
        case "voice.listen":
            dictation.start(id)
        case "voice.mute" where id == dictation.id:
            dictation.stop()
        case "voice.speak":
            guard let text = event["text"] as? String, !text.isEmpty, text.count <= 2000,
                  let voice = AVSpeechSynthesisVoice(language: "en-US") else {
                emit("outputError", id)
                return
            }
            cancel()
            let utterance = AVSpeechUtterance(string: text)
            utterance.voice = voice
            current = utterance
            playID = id
            synth.speak(utterance)
        case "voice.hold" where id == playID:
            synth.pauseSpeaking(at: .immediate)
        case "voice.resume" where id == playID:
            synth.continueSpeaking()
        case "voice.cancel" where id == playID:
            cancel()
        default: break
        }
    }

    private func cancel() {
        current = nil
        synth.stopSpeaking(at: .immediate)
    }

    func stop() {
        dictation.stop()
        cancel()
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didStart utterance: AVSpeechUtterance) {
        if utterance === current { emit("start", playID) }
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, willSpeakRangeOfSpeechString range: NSRange,
                           utterance: AVSpeechUtterance) {
        guard utterance === current else { return }
        // The word at this boundary has not played yet.
        emit("heard", playID, (utterance.speechString as NSString).substring(to: range.location))
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        guard utterance === current else { return }
        current = nil
        emit("end", playID)
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        guard utterance === current else { return }
        current = nil
        emit("outputError", playID)
    }
}
