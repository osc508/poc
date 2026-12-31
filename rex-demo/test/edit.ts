// One edit, from the tests: bun edit.ts PANE PATH DELAY ALL <<< {"old": ..., "new": ...}
import { checkFile, Helix } from "../plugin/player.ts"
const [pane, path, delay, all] = process.argv.slice(2)
const { old, now } = JSON.parse(await Bun.stdin.text())
try {
  checkFile(path!)
  const helix = await Helix.open({ pane, delay: Number(delay), oneUndo: process.env.ONE_UNDO === "1", log: (t) => console.error(t) })
  const start = Date.now()
  const r = await helix.edit(path!, old, now, all === "1")
  helix.close()
  console.log(JSON.stringify({ ok: true, lines: r.lines, play: r.ms, total: Date.now() - start, retried: r.retried }))
} catch (e: any) { console.log(JSON.stringify({ ok: false, error: e.message, kind: e.constructor.name })); process.exit(1) }
