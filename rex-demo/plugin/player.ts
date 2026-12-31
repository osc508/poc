// Plays an edit into a Helix that runs in `pane run helix -- hx`, line by line. Used by the OpenCode plugin and the tests.
// The descriptions and error messages of the edit tool are from OpenCode. See LICENSE.opencode.
import { connect, type Socket } from "node:net"
import { lstatSync, readFileSync, realpathSync, statSync } from "node:fs"
import { isAbsolute, resolve } from "node:path"

export type Options = { pane?: string; delay?: number; oneUndo?: boolean; signal?: AbortSignal; log?: (text: string) => void }
type Node = { id: number; role: string; label?: string; value?: string; description?: string; selection?: { anchor: number; focus: number } }
type State = { rev: number; focus: number; cwd: string; idle: number; nodes: Node[]; error?: string; timeout?: boolean }
type View = { state: State; node: Node; lines: string[]; first: number; last: number; total: number; modified: boolean }
/** One line of an edit: `lines` replaces `remove` lines from `at`. The line numbers are for the text as it is at that point. */
type Step = { at: number; remove: number; lines: string[] }

export class EditError extends Error {}
class Interrupted extends Error {}
const sleep = (ms: number) => new Promise<void>((done) => setTimeout(done, ms))
const points = (text: string) => [...text].length

/** The pane tool's folder for sockets. Only the current user can use it, or someone else could pretend to be Helix. */
export function folder(dir = `/tmp/osc508-pane-${process.getuid!()}`, uid = process.getuid!()) {
  let info
  try { info = lstatSync(dir) } catch { return dir } // not there, so nothing runs
  if (!info.isDirectory() || info.uid !== uid || info.mode & 0o077) throw new EditError(`${dir} is not private to you. Nothing was changed.`)
  return dir
}

class Pane {
  private buffer = ""
  private waiting: ((state: State) => void)[] = []
  private constructor(private socket: Socket, private name: string) {
    socket.setEncoding("utf8")
    socket.on("data", (data: string) => {
      this.buffer += data
      for (let end; (end = this.buffer.indexOf("\n")) >= 0; ) {
        const line = this.buffer.slice(0, end)
        this.buffer = this.buffer.slice(end + 1)
        this.waiting.shift()?.(JSON.parse(line))
      }
    })
    const gone = () => this.waiting.splice(0).forEach((done) => done({ error: "gone" } as State))
    socket.on("close", gone).on("error", gone)
  }
  static open(name: string) {
    if (!/^[A-Za-z0-9_-]{1,40}$/.test(name)) throw new EditError("A pane's name is letters, digits, - and _.")
    const dir = folder()
    return new Promise<Pane>((done, fail) => {
      const socket = connect(`${dir}/${name}.sock`)
      socket.once("connect", () => done(new Pane(socket, name)))
      socket.once("error", () => fail(new EditError(`No Helix pane is running. Start one with: pane run ${name} -- hx FILE. Nothing was changed.`)))
    })
  }
  async ask(request: object): Promise<State> {
    const state = await new Promise<State>((done) => {
      this.waiting.push(done)
      this.socket.write(JSON.stringify(request) + "\n")
    })
    if (state.error === "gone") throw new EditError("The Helix pane was closed during the edit.")
    if (state.error === "typing") throw new Interrupted()
    if (state.error && state.error !== "changed") throw new EditError(`Helix: ${state.error}`)
    return state
  }
  /** Waits for a tree that fits. Helix can send more than one for the same key. */
  async until(state: State, fits: (state: State) => boolean, ms = 1000) {
    for (const end = Date.now() + ms; !fits(state) && Date.now() < end; ) state = await this.ask({ do: "tree", since: state.rev, timeout: 0.1 })
    return state
  }
  close() { this.socket.destroy() }
}

export class Helix {
  private inserting = false // whether the player put Helix in insert mode
  private wasInserting = false // whether it was before the edit
  private constructor(private pane: Pane, private options: Options) {}
  static async open(options: Options = {}) { return new Helix(await Pane.open(options.pane ?? "helix"), options) }
  close() { this.pane.close() }

  private node(state: State, test: (node: Node) => boolean) { return state.nodes.find(test) }
  private prompt(state: State) { return this.node(state, (n) => n.role === "combobox" && n.label === "Command") }
  private status(state: State, text: string) { return this.node(state, (n) => n.role === "status" && n.label === text) }
  private messages(state: State) { return state.nodes.filter((n) => n.role === "status" && !/^(Normal|Insert|Select) mode$/.test(n.label ?? "")).map((n) => n.label!) }

  /** The focused document as it is on screen. */
  private view(state: State): View {
    const node = this.node(state, (n) => n.id === state.focus && n.role === "textbox")
    const at = node?.description?.match(/^lines (\d+) to (\d+) of (\d+)/)
    if (!node || !at) throw new EditError("Helix is showing something other than a file, such as a picker or a prompt. Close it and try again.")
    const [first, last, total] = at.slice(1).map((n) => Number(n) - 1) as [number, number, number]
    const lines = (node.value ?? "").split("\n")
    if (last < total) lines.pop() // the text ends with the line break of the last line on screen
    if (lines.length !== last - first + 1) throw new EditError("The visible lines are too long for one OSC 508 value.")
    return { state, node, lines, first, last, total: total + 1, modified: /, modified/.test(node.description!) }
  }

  /** Waits until nobody has typed for a moment, and goes to normal mode. */
  private async ready() {
    for (const end = Date.now() + 8000; ; await sleep(60)) {
      const state = await this.pane.ask({ do: "tree" })
      if (state.idle >= 0.6) {
        const field = state.nodes.find((n) => n.id === state.focus)?.role === "textbox"
        if (this.status(state, "Normal mode") && field) return state
        // Not on a command line or a picker: that would throw away what someone started.
        if (field && !this.inserting && this.status(state, "Insert mode")) this.wasInserting = true
        this.inserting = false
        if (field) await this.pane.ask({ do: "send", quiet: 0.6, text: "\x1b", timeout: 0.5 }).catch(ignore)
      }
      if (Date.now() > end) throw new EditError("Someone is using Helix: typing, or on its command line or in a picker. Try again when they're done.")
    }
  }

  /** Goes to insert mode for the edit, so that all of it is one undo step, or back. */
  private async insert(on: boolean) {
    if (on === this.inserting) return
    const mode = on ? "Insert mode" : "Normal mode"
    const state = await this.pane.until(await this.pane.ask({ do: "send", quiet: QUIET, text: on ? "i" : "\x1b", timeout: 1 }), (s) => !!this.status(s, mode))
    if (!this.status(state, mode)) throw new Interrupted()
    this.inserting = on
  }

  /** Runs a command on Helix's command line. The text goes into its field, never into the document. */
  private async command(text: string) {
    await this.insert(false)
    let state = await this.pane.ask({ do: "tree" })
    if (!this.status(state, "Normal mode")) throw new Interrupted()
    // What someone types meanwhile waits in the pane tool, or it would end up in the command.
    try { return await this.enter(state, text) } finally { await this.pane.ask({ do: "tree", hold: 0 }) }
  }
  private async enter(state: State, text: string) {
    state = await this.pane.until(await this.pane.ask({ do: "send", quiet: QUIET, hold: 2, text: ":", timeout: 1 }), (s) => !!this.prompt(s))
    const field = this.prompt(state)
    if (!field) throw new Interrupted()
    state = await this.pane.ask({ do: "act", quiet: QUIET, id: field.id, action: "set_value", arg: text, timeout: 1 })
    state = await this.pane.until(state, (s) => this.prompt(s)?.value === text)
    if (this.prompt(state)?.value !== text) throw new Interrupted()
    state = await this.pane.ask({ do: "send", quiet: QUIET, text: "\r", timeout: 1 })
    return this.pane.until(state, (s) => !this.prompt(s), 3000)
  }

  /** Shows a file. An open one keeps its unsaved changes. */
  private async show(path: string) {
    const here = (state: State) => {
      const label = this.node(state, (n) => n.id === state.focus && n.role === "textbox")?.label
      return label !== undefined && real(isAbsolute(label) ? label : resolve(state.cwd, label.replace(/^~(?=\/)/, process.env.HOME ?? "~"))) === real(path)
    }
    let state = await this.ready()
    if (here(state)) return
    state = await this.command(`open '${path.replaceAll("'", "''")}'`)
    if (!here(state)) throw new EditError(`Helix couldn't open ${path}: ${this.messages(state).join(" ") || "no message"}`)
  }

  /** The whole text, which Helix only sends one screen at a time. Unsaved changes are in it. */
  private async read(): Promise<string[]> {
    let view = this.view(await this.pane.ask({ do: "tree" }))
    const text: (string | undefined)[] = Array(view.total).fill(undefined)
    for (let left = view.total + 2; ; left--) {
      view.lines.forEach((line, i) => (text[view.first + i] = line))
      const from = text.indexOf(undefined)
      if (from < 0) return text as string[]
      if (!left) throw new EditError("Couldn't read the whole file from Helix.")
      // Going down, the line has to be a few above the bottom, because Helix keeps lines around the cursor in view.
      const height = view.last - view.first + 1
      const next = this.view(await this.command(`goto ${Math.min(view.total, from > view.last ? from + Math.max(1, height - 6) : from + 1)}`))
      if (next.total !== view.total) throw new Interrupted()
      view = next
    }
  }

  /** Replaces text in Helix's document and saves it. Returns the whole text before and after. */
  async edit(path: string, oldString: string, newString: string, replaceAll = false, authorize?: (before: string, after: string) => Promise<void>) {
    await this.show(path)
    let doc: string[]
    try { doc = await this.read() } catch (error) { if (!(error instanceof Interrupted)) throw error; await this.show(path); doc = await this.read() }
    // Helix still has the old text of a file that something else has changed. Without unsaved changes, it can read it again.
    if (doc.join("\n") !== readFileSync(path, "utf8") && !this.view(await this.pane.ask({ do: "tree" })).modified) {
      await this.command("reload")
      doc = await this.read()
      if (doc.join("\n") !== readFileSync(path, "utf8")) throw new EditError(`Helix doesn't show ${path} as it is on disk. Nothing was changed.`)
    }
    const before = doc.join("\n")
    checkText(before)
    checkText(newString)
    const found = find(before, oldString)
    const after = replace(before, replaceAll ? found : found.slice(0, 1), oldString, newString)
    // Like the built-in tool: ask first, then say what's wrong with the match.
    await authorize?.(before, found.length === 1 || replaceAll ? after : before)
    if (!found.length) throw new EditError(`Could not find oldString in ${path}. It must match exactly, including whitespace and indentation.`)
    if (found.length > 1 && !replaceAll)
      throw new EditError(`Found ${found.length} matches for oldString, but expected exactly one. Add more surrounding context to make oldString unique, or set replaceAll to true to replace every occurrence.`)
    if (after === before) throw new EditError("No changes to apply: the edit leaves the file unchanged.")
    const steps = plan(doc, after.split("\n"))
    const started = Date.now()
    let result = after, retried = false
    for (let done = 0; ; ) {
      try {
        // The permission question can have taken a while, so look again.
        await this.show(path)
        for (; done < steps.length; done++) {
          this.options.signal?.throwIfAborted()
          await this.step(doc, steps[done]!)
          await sleep(this.options.delay ?? 60)
        }
        await this.save(path, doc)
        if (this.wasInserting) await this.insert(true).catch(ignore)
        break
      } catch (error) {
        if (!(error instanceof Interrupted)) throw error
        const partly = done ? ` ${done} of ${steps.length} lines of the edit are in Helix, unsaved.` : " Nothing was changed."
        const stopped = new EditError(`Someone typed in Helix during the edit, so it stopped.${partly} Their typing is untouched. Read the file again before you retry.`)
        if (retried) { await this.leave(); throw stopped }
        retried = true
        this.options.log?.(`interrupted at line ${done} of ${steps.length}, reading again`)
        await this.show(path)
        const now = await this.read().catch((e) => { throw e instanceof Interrupted ? stopped : e })
        const moved = follow(doc, now, steps.slice(done), steps[done - 1])
        if (!moved) { await this.leave(); throw stopped }
        if (moved.applied) done++
        doc = now
        for (const step of steps.slice(done)) step.at += moved.by
        result = undefined!
      }
    }
    return { before, after: result ?? doc.join("\n"), replacements: replaceAll ? found.length : 1, lines: steps.length, ms: Date.now() - started, retried }
  }

  /** After a failed edit: back to normal mode, unless someone is typing. */
  private async leave() { await this.insert(false).catch(ignore) }

  /** Does one step in Helix and in `doc`, and checks that Helix then has exactly what `doc` has. */
  private async step(doc: string[], step: Step, tries = 50): Promise<void> {
    if (!tries) throw new EditError("Helix keeps changing what it shows, so the edit stopped.")
    let view = this.view(await this.pane.ask({ do: "tree" }))
    if (view.total !== doc.length || !same(doc, view)) throw new Interrupted()
    const last = step.at + Math.max(step.remove, 1) - 1
    if (step.at < view.first || Math.min(last, doc.length - 1) > view.last) {
      view = this.view(await this.command(`goto ${Math.min(step.at + 1, doc.length)}`))
      if (view.total !== doc.length || !same(doc, view)) throw new Interrupted()
    }
    if (this.options.oneUndo && !this.inserting) { await this.insert(true); return this.step(doc, step, tries - 1) }
    const next = doc.slice()
    next.splice(step.at, step.remove, ...step.lines)
    const until = view.last + 1 + step.lines.length - step.remove
    const value = next.slice(view.first, until).join("\n") + (view.last < doc.length - 1 ? "\n" : "")
    let state = await this.pane.ask({ do: "act", quiet: QUIET, rev: view.state.rev, id: view.node.id, action: "set_value", arg: value, timeout: 1 })
    // Another tree for the same text came in between, or one with someone's typing. The checks at the top tell which.
    if (state.error) return this.step(doc, step, tries - 1)
    const fits = (s: State) => { const v = this.view(s); return v.total === next.length && same(next, v) }
    view = this.view((state = await this.pane.until(state, fits, 700)))
    if (view.total !== next.length || !same(next, view)) throw new Interrupted()
    doc.splice(0, doc.length, ...next)
    // Put the cursor at the end of the new line, as typing would. Helix scrolls to it.
    const at = Math.min(step.at + Math.max(step.lines.length, 1) - 1, view.last)
    if (at >= view.first) {
      const offset = points(doc.slice(view.first, at).map((line) => line + "\n").join("")) + points(doc[at]!)
      if (view.node.selection?.focus !== offset)
        await this.pane.ask({ do: "act", quiet: QUIET, rev: state.rev, id: view.node.id, action: "set_selection", arg: { anchor: offset, focus: offset }, timeout: 0.3 })
    }
  }

  private async save(path: string, doc: string[]) {
    if (realpathSync(path) !== path) throw new EditError(`${path} leads somewhere else now. The edit is in Helix, unsaved.`)
    let state = await this.command("w")
    for (const end = Date.now() + 5000; this.view(state).modified; state = await this.pane.ask({ do: "tree", since: state.rev, timeout: 0.5 }))
      if (Date.now() > end) throw new EditError(`Helix didn't save ${path}: ${this.messages(state).join(" ") || "no message"}. The edit is in Helix, unsaved.`)
    if (readFileSync(path, "utf8") !== doc.join("\n")) throw new EditError(`Helix saved ${path}, but the file isn't what the edit should have made. Read it before you go on.`)
  }
}

/** How long nobody may have typed for before something is sent to Helix, in seconds. */
const QUIET = 0.15
const ignore = (error: unknown) => { if (!(error instanceof Interrupted)) throw error; return undefined as never }
const real = (path: string) => { try { return realpathSync(path) } catch { return path } }
const same = (doc: string[], view: View) => view.lines.every((line, i) => line === doc[view.first + i])
const find = (text: string, search: string) => {
  const found: number[] = []
  if (!search) return found
  for (let at = text.indexOf(search); at >= 0; at = text.indexOf(search, at + search.length)) found.push(at)
  return found
}
const replace = (text: string, at: number[], old: string, now: string) => {
  let out = "", end = 0
  for (const i of at) { out += text.slice(end, i) + now; end = i + old.length }
  return out + text.slice(end)
}

/** The steps from one text to another, one line each, from top to bottom. Lines that stay are left alone. */
export function plan(before: string[], after: string[]): Step[] {
  let top = 0, end = 0
  while (top < before.length && top < after.length && before[top] === after[top]) top++
  while (end < before.length - top && end < after.length - top && before.at(-1 - end) === after.at(-1 - end)) end++
  const a = before.slice(top, before.length - end), b = after.slice(top, after.length - end)
  const table = Array.from({ length: a.length + 1 }, () => new Uint32Array(b.length + 1))
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) table[i]![j] = a[i] === b[j] ? table[i + 1]![j + 1]! + 1 : Math.max(table[i + 1]![j]!, table[i]![j + 1]!)
  const steps: Step[] = []
  let i = 0, j = 0, at = top
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) { i++; j++; at++; continue }
    let gone = 0, come = 0
    while (i + gone < a.length || j + come < b.length) {
      if (i + gone < a.length && j + come < b.length && a[i + gone] === b[j + come]) break
      if (j + come >= b.length || (i + gone < a.length && table[i + gone + 1]![j + come]! >= table[i + gone]![j + come + 1]!)) gone++
      else come++
    }
    for (let k = 0; k < Math.max(gone, come); k++) {
      steps.push({ at, remove: k < gone ? 1 : 0, lines: k < come ? [b[j + k]!] : [] })
      if (k < come) at++
    }
    i += gone; j += come
  }
  return steps
}

/** Where the rest of an edit goes after someone typed. Undefined if they typed inside the lines it touches. */
function follow(doc: string[], now: string[], left: Step[], last?: Step): { by: number; applied: boolean } | undefined {
  // The step that was interrupted may have been done before the typing arrived.
  const tries = [{ text: doc, applied: false }]
  if (left[0]) { const text = doc.slice(); text.splice(left[0].at, left[0].remove, ...left[0].lines); tries.unshift({ text, applied: true }) }
  for (const { text, applied } of tries) {
    let top = 0, end = 0
    while (top < text.length && top < now.length && text[top] === now[top]) top++
    while (end < Math.min(text.length, now.length) - top && text.at(-1 - end) === now.at(-1 - end)) end++
    const rest = applied ? left.slice(1) : left
    const from = Math.min(...[last, ...left].filter((s) => s !== undefined).map((s) => s.at))
    // How far down the lines go that are still to change, in `text`.
    let to = from, shift = 0
    for (const s of rest) { to = Math.max(to, s.at - shift + s.remove); shift += s.lines.length - s.remove }
    if (applied) to = Math.max(to, left[0]!.at + left[0]!.lines.length)
    if (top >= text.length && now.length === text.length) return { by: 0, applied }
    if (top >= to) return { by: 0, applied }
    if (text.length - end <= from) return { by: now.length - text.length, applied }
  }
}

/** What can't go through Helix and OSC 508 unchanged. The pane tool drops control characters, and Helix only sends part of a very long line. */
export function checkText(text: string) {
  if (text.includes("\r\n")) throw new EditError("This only edits files with Unix line endings (LF), not Windows ones (CRLF).")
  if (/[\0-\x08\x0b-\x1f\x7f-\x9f]/.test(text)) throw new EditError("This doesn't edit text with control characters in it.")
  if (text.split("\n").some((line) => Buffer.byteLength(line) > 16_000)) throw new EditError("This doesn't edit text with a line of more than 16,000 bytes.")
}

/** Checks a file before Helix opens it. `path` has to be a real path, without symlinks. */
export function checkFile(path: string) {
  if (!statSync(path).isFile()) throw new EditError(`Not a file: ${path}`)
  const bytes = readFileSync(path), text = bytes.toString("utf8")
  if (!Buffer.from(text).equals(bytes) || text.startsWith("\ufeff")) throw new EditError("This only edits UTF-8 text without a byte order mark.")
  checkText(text)
}
