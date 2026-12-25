// rec <out.mp4> <x> <y> <w> <h> <pixel w> <pixel h> <max seconds>
// Records part of the main screen with the system's sound, until SIGINT.
import ScreenCaptureKit
import AVFoundation
import AppKit
final class Out: NSObject, SCRecordingOutputDelegate, SCStreamDelegate {
    func recordingOutputDidStartRecording(_ o: SCRecordingOutput) { print("recording"); fflush(stdout) }
    func recordingOutput(_ o: SCRecordingOutput, didFailWithError e: Error) { print("failed", e); exit(1) }
    func recordingOutputDidFinishRecording(_ o: SCRecordingOutput) { print("saved"); exit(0) }
}
let a = CommandLine.arguments, n = a[2...].map { Double($0)! }
_ = NSApplication.shared
let out = Out()
var stream: SCStream!
Task {
    do {
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        let display = content.displays.first { $0.displayID == CGMainDisplayID() }!
        let c = SCStreamConfiguration()
        c.sourceRect = CGRect(x: n[0], y: n[1], width: n[2], height: n[3])
        c.width = Int(n[4]); c.height = Int(n[5]); c.scalesToFit = true
        c.minimumFrameInterval = CMTime(value: 1, timescale: 30)
        c.capturesAudio = true; c.sampleRate = 48000; c.channelCount = 2; c.showsCursor = false
        stream = SCStream(filter: SCContentFilter(display: display, excludingWindows: []), configuration: c, delegate: out)
        let r = SCRecordingOutputConfiguration()
        r.outputURL = URL(fileURLWithPath: a[1]); r.outputFileType = .mp4; r.videoCodecType = .h264
        try stream.addRecordingOutput(SCRecordingOutput(configuration: r, delegate: out))
        try await stream.startCapture()
    } catch { print("failed", error); exit(1) }
}
func stop() { Task { try? await stream.stopCapture(); try? await Task.sleep(for: .seconds(3)); exit(0) } }
signal(SIGINT, SIG_IGN)
let s = DispatchSource.makeSignalSource(signal: SIGINT, queue: .main); s.setEventHandler { stop() }; s.resume()
DispatchQueue.main.asyncAfter(deadline: .now() + n[6]) { stop() }
RunLoop.main.run()
