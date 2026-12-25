import CoreGraphics
for (n,t) in [("key",CGEventType.keyDown),("move",.mouseMoved),("click",.leftMouseDown),("scroll",.scrollWheel)] { print(n, Int(CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: t)), Int(CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: t))) }
