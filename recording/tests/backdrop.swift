// backdrop <x> <y> <w> <h>   A plain black window that never takes the focus, to film in front of.
import AppKit
let n = CommandLine.arguments[1...].map { Double($0)! }
let app = NSApplication.shared; app.setActivationPolicy(.accessory)
let screen = NSScreen.screens[0].frame.height
let w = NSPanel(contentRect: NSRect(x: n[0], y: screen - n[1] - n[3], width: n[2], height: n[3]), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
w.backgroundColor = .black; w.hidesOnDeactivate = false; w.level = .normal; w.ignoresMouseEvents = true
w.setAccessibilityElement(false); w.orderFrontRegardless(); print("up"); fflush(stdout); app.run()
