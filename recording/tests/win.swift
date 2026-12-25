import CoreGraphics
let pid = Int(CommandLine.arguments[1])!
for w in CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) as! [[String:Any]] where w["kCGWindowOwnerPID"] as? Int == pid && w["kCGWindowLayer"] as? Int == 0 {
  let b = w["kCGWindowBounds"] as! [String:Any]; if (b["Width"] as! Double) > 200 && (w["kCGWindowIsOnscreen"] as? Bool ?? false) { print(w["kCGWindowNumber"]!, b["X"]!, b["Y"]!, b["Width"]!, b["Height"]!) } }
