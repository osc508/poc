// A unified diff with one hunk, without a dependency.
export function structuredPatch(file: string, before: string, after: string) {
  const a = before.split("\n"), b = after.split("\n")
  if (a.at(-1) === "" && b.at(-1) === "") { a.pop(); b.pop() }
  let top = 0, end = 0
  while (top < a.length && top < b.length && a[top] === b[top]) top++
  while (end < Math.min(a.length, b.length) - top && a.at(-1 - end) === b.at(-1 - end)) end++
  const from = Math.max(0, top - 3), tail = Math.min(3, end)
  const lines = [
    ...a.slice(from, top).map((l) => " " + l),
    ...a.slice(top, a.length - end).map((l) => "-" + l),
    ...b.slice(top, b.length - end).map((l) => "+" + l),
    ...a.slice(a.length - end, a.length - end + tail).map((l) => " " + l),
  ]
  const size = (sign: string) => lines.filter((l) => l[0] === " " || l[0] === sign).length
  return { file, lines, head: `@@ -${from + 1},${size("-")} +${from + 1},${size("+")} @@` }
}
export const formatPatch = (p: ReturnType<typeof structuredPatch>) => `Index: ${p.file}\n${"=".repeat(67)}\n--- ${p.file}\n+++ ${p.file}\n${p.head}\n${p.lines.join("\n")}\n`
