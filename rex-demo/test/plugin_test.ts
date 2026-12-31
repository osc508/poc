// The plugin with a made-up OpenCode: which tools there are, when it asks, and which files it refuses. Needs no Helix.
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, symlinkSync, writeFileSync } from "node:fs"
import { createServer } from "node:net"
import { tmpdir } from "node:os"
import { join } from "node:path"
import plugin from "../plugin/index.ts"
import { folder, plan } from "../plugin/player.ts"

let failed = 0
const check = (name: string, good: boolean, detail: unknown = "") => { if (!good) failed++; console.log(`${good ? "PASS" : "FAIL"} ${name}${good ? "" : `\n     ${detail}`}`) }
const base = realpathSync(mkdtempSync(join(tmpdir(), "plugin-"))), project = join(base, "project")
mkdirSync(join(project, "sub"), { recursive: true })
for (const [file, text] of [["project/a.txt", "one\n"], ["secret.txt", "one\n"], ["project/..odd.txt", "one\n"], ["project2.txt", "one\n"]]) writeFileSync(join(base, file!), text!)
symlinkSync(join(base, "secret.txt"), join(project, "link.txt")); symlinkSync(base, join(project, "up")); symlinkSync(join(project, "a.txt"), join(project, "sub/same.txt")); symlinkSync(project, join(base, "alias"))

/** The edit tool. `open` is a program that says what it was given, and then that it failed. */
async function setup(directory: string, options = {}) {
  const tools = new Map<string, any>([["edit", { description: "X. If there is no exact match, the edit retries a, b. Y." }], ["write", {}], ["patch", {}], ["read", {}]]), asked: any[] = []
  await plugin.setup({ options: { pane: "nobody", onlyEdit: true, delay: 0, ...options }, location: { directory }, permission: { assert: async (r: any) => { asked.push(r); throw new Error("denied") } },
    tool: { transform: async (f: any) => f({ get: (n: string) => tools.get(n), remove: (n: string) => tools.delete(n), add: (t: any) => tools.set(t.name, t) }) } })
  const edit = (path: string, oldString = "one", newString = "two") => tools.get("edit").execute({ path, oldString, newString }, { sessionID: "s", messageID: "m", id: "c", agent: "build", signal: new AbortController().signal }).then(() => "done", (e: any) => e.message as string)
  return { tools, asked, edit }
}
const { tools, edit } = await setup(project)
check("write and patch are gone, edit asks for the edit permission", [...tools.keys()].join() === "edit,read" && tools.get("edit").options.permission === "edit", [...tools.keys()])
for (const path of ["../secret.txt", join(base, "secret.txt"), "link.txt", "up/secret.txt", "../project2.txt", ".", "sub/../../secret.txt"]) { const e = await edit(path); check(`${path.replace(base, "")} is refused`, e.includes("only edits files in the project"), e) }
for (const [path, want] of [["sub", "Not a file"], ["none.txt", "File not found"], ["a.txt\n:sh x", "control characters"]]) { const e = await edit(path!); check(`${JSON.stringify(path)}: ${want}`, e.includes(want!), e) }
for (const path of ["a.txt", "sub/same.txt", "..odd.txt", join(base, "alias/a.txt")]) { const e = await edit(path); check(`${path.replace(base, "")} is in the project`, e.includes("No Helix pane is running"), e) }

const opener = join(base, "open"); writeFileSync(opener, `#!/bin/sh\nprintf '%s|' "$#" "$@" > '${base}/args'\nexit 1\n`); chmodSync(opener, 0o755)
const odd = "$(touch OOPS);`x` 'q' \"d\".txt"; writeFileSync(join(project, odd), "one\n")
const e = await (await setup(project, { open: opener })).edit(odd)
check("the pane is opened without a shell, and the file name is one argument", readFileSync(join(base, "args"), "utf8") === `2|nobody|${join(project, odd)}|` && e.includes("Helix didn't open"), e)

// A pretend Helix that only shows a file, to see what is sent to it when the permission is refused.
const pane = `plugin-test-${process.pid}`, sent: any[] = []; mkdirSync(folder(), { recursive: true, mode: 0o700 })
const server = createServer((socket) => socket.on("data", (data) => { for (const line of data.toString().trim().split("\n")) { sent.push(JSON.parse(line))
  socket.write(JSON.stringify({ rev: 1, focus: 1, cwd: project, idle: 9, nodes: [{ id: 1, role: "textbox", label: "a.txt", value: "one\n", description: "lines 1 to 2 of 2" }, { id: 2, role: "status", label: "Normal mode" }] }) + "\n") } }))
await new Promise<void>((done) => server.listen(`${folder()}/${pane}.sock`, done))
const refused = await setup(project, { pane }), answer = await refused.edit("a.txt")
check("it asks before it changes anything, and a refusal stops it", answer === "denied" && refused.asked.length === 1 && refused.asked[0].action === "edit" && refused.asked[0].resources[0] === "a.txt" && refused.asked[0].metadata.files[0].patch.includes("+two") && sent.length > 0 && sent.every((r) => r.do === "tree") && readFileSync(join(project, "a.txt"), "utf8") === "one\n", JSON.stringify([answer, refused.asked, sent]))
server.close()

const throws = (f: () => unknown) => { try { f(); return false } catch { return true } }
const dir = join(base, "sockets"); mkdirSync(dir, { mode: 0o700 }); symlinkSync(dir, join(base, "sockets-link"))
check("a private folder for sockets is used", folder(dir) === dir)
check("another user's folder is refused", throws(() => folder(dir, process.getuid!() + 1))); check("a symlink to one is refused", throws(() => folder(join(base, "sockets-link"))))
chmodSync(dir, 0o750); check("one that others can use is refused", throws(() => folder(dir)))

let wrong = 0
for (let t = 0; t < 20000; t++) {
  const text = () => Array.from({ length: (Math.random() * 9) | 0 }, () => "abcd"[(Math.random() * 4) | 0]!)
  const a = text(), b = text(), d = a.slice()
  for (const s of plan(a, b)) { if (s.remove > 1 || s.lines.length > 1) wrong++; d.splice(s.at, s.remove, ...s.lines) }
  if (d.join() !== b.join()) wrong++
}
check("20,000 random edits, one line at a time, end in the right text", !wrong, wrong)
console.log(failed ? `${failed} failed` : "all passed")
process.exit(failed ? 1 : 0)
