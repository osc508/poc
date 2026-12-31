// Replaces OpenCode's `edit` with one that plays the change into the Helix pane. An experiment.
// The descriptions are from OpenCode. See LICENSE.opencode.
import { execFile } from "node:child_process"
import { realpathSync } from "node:fs"
import { isAbsolute, relative, resolve, sep } from "node:path"
import { structuredPatch, formatPatch } from "./patch.ts"
import { checkFile, Helix } from "./player.ts"

export default {
  id: "helix-edit",
  async setup(ctx: any) {
    const { pane = "helix", delay = 60, oneUndo = false, onlyEdit = false, open } = ctx.options as { pane?: string; delay?: number; oneUndo?: boolean; onlyEdit?: boolean; open?: string }
    let queue: Promise<unknown> = Promise.resolve() // one edit at a time: there's one cursor
    await ctx.tool.transform((editor: any) => {
      if (onlyEdit) for (const name of ["write", "patch"]) editor.remove(name)
      const description = editor.get("edit")?.description ?? "Edit the contents of a file by finding and replacing exact text."
      editor.add({
        name: "edit",
        description: description.replace(/ If there is no exact match, the edit retries[^.]*\./, "") +
          " The edit is made in the user's open Helix editor, on the text it has there, including changes that aren't saved yet, and the file is saved afterwards.",
        options: { codemode: false, permission: "edit" },
        input: {
          type: "object",
          properties: {
            path: { type: "string", description: "File to edit" },
            oldString: { type: "string", description: "Exact text to find and replace" },
            newString: { type: "string", description: "Text to replace oldString with (must differ from oldString)" },
            replaceAll: { type: "boolean", description: "Whether to replace every occurrence of oldString. When false, oldString must match exactly once. Defaults to false." },
          },
          required: ["path", "oldString", "newString"],
          additionalProperties: false,
        },
        execute: async (input: any, context: any) => {
          if (input.oldString === input.newString) throw new Error("No changes to apply: oldString and newString are identical.")
          if (input.oldString === "") throw new Error("oldString must not be empty.")
          const run = async () => {
            const { path, resource } = inside(ctx.location.directory, input.path)
            checkFile(path)
            if (open) await start(open, pane, path)
            const helix = await Helix.open({ pane, delay, oneUndo, signal: context.signal })
            try {
              const done = await helix.edit(path, input.oldString, input.newString, input.replaceAll === true, (before, after) =>
                ctx.permission.assert({
                  sessionID: context.sessionID, agent: context.agent, source: { type: "tool", messageID: context.messageID, id: context.id },
                  action: "edit", resources: [resource], save: ["*"], metadata: before === after ? undefined : { files: [diff(resource, before, after)] },
                }))
              return {
                content: `Edited ${resource} in Helix and saved it (${done.replacements} replacement${done.replacements === 1 ? "" : "s"})`,
                metadata: { files: [diff(resource, done.before, done.after)] },
              }
            } finally { helix.close() }
          }
          const mine = queue.then(run, run)
          queue = mine.catch(() => {})
          return mine
        },
      })
    })
  },
}

/** Where a file really is, with symlinks followed, and its path in the project. It has to be in the project. */
export function inside(project: string, file: string) {
  if (/[\0-\x1f\x7f-\x9f]/.test(file)) throw new Error("The path has control characters in it.")
  const root = realpathSync(project)
  let path
  try { path = realpathSync(resolve(root, file)) } catch { throw new Error(`File not found: ${file}`) }
  const resource = relative(root, path)
  if (!resource || resource === ".." || resource.startsWith(".." + sep) || isAbsolute(resource)) throw new Error("This only edits files in the project.")
  return { path, resource }
}

/** Runs the program that opens the Helix pane on the file, if there is none yet. It returns when Helix is ready. */
function start(open: string, pane: string, path: string) {
  return new Promise<void>((done, fail) => execFile(open, [pane, path], { timeout: 20_000 }, (error, out, err) => error ? fail(new Error(`Helix didn't open. Nothing was changed. ${err || out}`)) : done()))
}

function diff(file: string, before: string, after: string) {
  const patch = structuredPatch(file, before, after)
  const count = (sign: string) => patch.lines.filter((line) => line[0] === sign).length
  return { file, patch: formatPatch(patch), status: "modified", additions: count("+"), deletions: count("-") }
}
