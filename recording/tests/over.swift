// over <x> <y> <w> <h> <pid>   Every window in that part of the screen above the one of <pid>, from the front: pid layer owner x y w h
import CoreGraphics
let n = CommandLine.arguments[1...].map { Double($0)! }, r = CGRect(x: n[0], y: n[1], width: n[2], height: n[3])
for w in CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as! [[String: Any]] {
  let b = CGRect(dictionaryRepresentation: w["kCGWindowBounds"] as! CFDictionary)!
  if (w["kCGWindowAlpha"] as? Double ?? 1) == 0 || !b.intersects(r) { continue }
  let p = w["kCGWindowOwnerPID"] as! Int
  print(p, w["kCGWindowLayer"]!, (w["kCGWindowOwnerName"] as? String ?? "?").replacingOccurrences(of: " ", with: "_"), b.minX, b.minY, b.width, b.height)
  if p == Int(n[4]) && b.contains(r) { break }
}
