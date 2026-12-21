#!/usr/bin/env python3
"""Turn a Claude Code session transcript (.jsonl) into readable, redacted Markdown.

    python3 transcripts/tools/export.py SESSION.jsonl --title "fzf" -o transcripts/2026-12-19-fzf.md

What's kept: Henry's messages, the coordinator's notes (the Claude session
that runs the project and briefs each thread), Claude's replies to Henry,
its checklists, its own text, and every tool call with a shortened result.

What's dropped: thinking, system prompts and reminders, tool and skill
listings, images and screenshots, request metadata, message and session ids.

What's rewritten: see REDACTIONS below. Paths under the home folder become
`~`, temporary and scratch folders get short placeholders, private claude.ai
links and email addresses other than Henry's are replaced, and anything that
looks like a credential is replaced and reported.

The output still has to be read by a person before it's published. Run
`scan.py` on it for a list of anything that looks sensitive.
"""
import argparse
import html
import json
import re
import sys

MAX_RESULT_LINES = 15
MAX_RESULT_CHARS = 1500
MAX_INPUT_LINES = 60
MAX_INPUT_CHARS = 5000
KEEP_EMAILS = {"henry@catalinismith.se", "noreply@anthropic.com"}

# (pattern, replacement), applied in order to every piece of text written out.
REDACTIONS = [
    # Credentials first, so nothing later can split them.
    (r"sk-ant-[A-Za-z0-9_-]{10,}", "<redacted:anthropic-key>"),
    (r"\bgh[pousr]_[A-Za-z0-9]{20,}", "<redacted:github-token>"),
    (r"\bgithub_pat_[A-Za-z0-9_]{20,}", "<redacted:github-token>"),
    (r"\bsk-[A-Za-z0-9]{32,}", "<redacted:api-key>"),
    (r"\bAKIA[0-9A-Z]{16}\b", "<redacted:aws-key>"),
    (r"\bxox[abposr]-[A-Za-z0-9-]{10,}", "<redacted:slack-token>"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----", "<redacted:private-key>"),
    (r"(?i)(authorization:\s*(?:bearer|token)\s+)[A-Za-z0-9._~+/-]{16,}=*", r"\1<redacted>"),
    (r"(?i)\b(api[_-]?key|secret|password|passwd|token)(\s*[=:]\s*)(['\"]?)[A-Za-z0-9._~+/-]{16,}\3",
     r"\1\2\3<redacted>\3"),
    # Machine paths.
    (r"/private/tmp/claude-\d+/s/\d+/scratchpad", "$SCRATCH"),
    (r"/tmp/claude-\d+/s/\d+/scratchpad", "$SCRATCH"),
    (r"/(?:private/)?var/folders/[A-Za-z0-9_]{2}/[A-Za-z0-9_]+/T", "$TMPDIR"),
    (r"/Users/henrycatalinismith(?=/|\b)", "~"),
    (r"/(?:private/)?tmp/claude-\d+/[^\s\"'`)]*", "$CLAUDE_TMP"),
    (r"Henrys-MacBook-[A-Za-z0-9-]*", "<host>"),
    (r"(?<![\w.-])-Users-henrycatalinismith[\w-]*", "<claude-projects-dir>"),
    (r"(?<=[\s\"'(`])/mnt/project-files/", "project-files/"),
    # Project plumbing.
    (r"https://claude\.ai/[^\s)\]\"'>]+", "<private claude.ai link>"),
    (r"\b(?:cmsg|chan|session|user|toolu|msg|req|file)_01[A-Za-z0-9]{10,}\b", "<id>"),
    (r"\blocal_[0-9a-f-]{8,}\b", "<id>"),
    (r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "<uuid>"),
    (r"\bnonce=\"[0-9a-f]+\"", 'nonce="…"'),
]
REDACTIONS = [(re.compile(p), r) for p, r in REDACTIONS]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CREDENTIAL_TAGS = ("<redacted:", "<redacted>")

found = {"credentials": 0, "emails": set()}


def redact(text):
    if not text:
        return ""
    for pattern, repl in REDACTIONS:
        text = pattern.sub(repl, text)

    def email(m):
        addr = m.group(0)
        domain = addr.split("@", 1)[1].lower()
        if addr.lower() in KEEP_EMAILS or domain in ("example.com", "example.org", "users.noreply.github.com") \
                or re.search(r"\.(patch|tgz|js|ts|json|lock|git)$", addr) or domain.endswith(("github.com",)):
            return addr
        found["emails"].add(addr)
        return "<email>"
    text = EMAIL.sub(email, text)
    return text


BOILERPLATE = [
    r"<system-reminder>[\s\S]*?</system-reminder>",
    r"Untrusted content follows\.[^\n]*\n",
    r"<child-session-output[^>]*>\s*Relayed session output[^\n]*\n",
    r"</child-session-output[^>]*>",
    r"<untrusted-[a-z-]+[^>]*>|</untrusted-[a-z-]+[^>]*>",
    r"Library file saved on this device at the path below\.[^\n]*\n",
    r"\n?Shell cwd was reset to [^\n]*",
]


def strip_tags(text):
    for b in BOILERPLATE:
        text = re.sub(b, "", text)
    text = re.sub(r"<persisted-output>[\s\S]*?</persisted-output>",
                  lambda m: "(output saved to a file; first lines:)\n" + m.group(0)[18:600], text)
    return text


def shorten(text, lines=MAX_RESULT_LINES, chars=MAX_RESULT_CHARS):
    text = redact(text).rstrip()  # before cutting, so no path or key is cut in half
    out = text.splitlines()
    cut = False
    if len(out) > lines:
        out, cut = out[:lines], True
    text2 = "\n".join(out)
    if len(text2) > chars:
        text2, cut = text2[:chars], True
    if cut:
        total = len(text.splitlines())
        text2 += f"\n… ({total} lines, {len(text)} characters in all)"
    return text2


def fence(text, lang=""):
    ticks = "```"
    while ticks in text:
        ticks += "`"
    return f"{ticks}{lang}\n{text}\n{ticks}"


def quote(text):
    return "\n".join("> " + line if line else ">" for line in text.splitlines())


def result_text(content):
    if isinstance(content, str):
        return content
    parts = []
    for b in content or []:
        if b.get("type") == "text":
            parts.append(b["text"])
        elif b.get("type") == "image":
            parts.append("[image omitted]")
        elif b.get("type") == "tool_reference":
            parts.append(f"[tool {b.get('tool_name', '')}]")
    return "\n".join(parts)


def human_messages(text):
    """Pull Henry's own messages and the coordinator's notes out of a wake or relay."""
    out = []
    for m in re.finditer(r"<message\b([^>]*)>([\s\S]*?)</message>", text):
        attrs, body = m.groups()
        if 'trust="principal"' in attrs or 'from="human"' in attrs:
            name = re.search(r'author="([^"]*)"', attrs)
            out.append(("person", name.group(1) if name else "Henry", body))
    for m in re.finditer(r"<relay\b[^>]*>([\s\S]*?)</relay>", text):
        relay = m.group(1)
        for c in re.finditer(r"<cited\b([^>]*)>([\s\S]*?)</cited>", relay):
            attrs, body = c.groups()
            who = "person" if 'author="user"' in attrs else "coordinator-quoted"
            name = re.search(r'name="([^"]*)"', attrs)
            out.append((who, name.group(1) if name else ("Henry" if who == "person" else "Coordinator"), body))
        for n in re.finditer(r"<note>([\s\S]*?)</note>", relay):
            out.append(("coordinator", "Coordinator", n.group(1)))
    for m in re.finditer(r"<side-sessions-event>([\s\S]*?)</side-sessions-event>", text):
        out.append(("event", "Session event", m.group(1)))
    return out


def dedent(text):
    lines = html.unescape(text).strip("\n").splitlines()
    pad = min((len(x) - len(x.lstrip()) for x in lines if x.strip()), default=0)
    return "\n".join(x[pad:] for x in lines).strip()


# Commands whose output shows what else is on the machine: processes, personal
# folders, logs, other sessions. The command is kept and the output dropped.
PRIVATE_OUTPUT = re.compile(
    r"\bps (aux|-[a-z]*[ax])|\bpgrep\b|\blsof\b|~/(Downloads|Desktop|\.Trash|Library/Logs)|ls -d ~/\*|"
    r"defaults read|debug\.sh|list-sessions|events\.jsonl|calls\.jsonl|state\.json|DiagnosticReports|"
    r"(^|[;&|]\s*)env\s*(\||$)|\bhistory\b\s*(\||$)|\bsecurity\b|\bwho\b|\blast\b\s")
OMITTED = "(output omitted: it showed processes, files or logs from Henry's machine)"
PROJECT_DATA_TOOLS = {"mcp__hearthbot__read_thread", "mcp__hearthbot__list_threads", "mcp__hearthbot__read_project_chat",
                      "mcp__hearthbot__read_messages_by_id", "mcp__hearthbot__list_devices",
                      "mcp__hearthbot__get_device_info", "mcp__hearthbot__list_project_files",
                      "mcp__hearthbot__list_project_artifacts", "mcp__hearthbot__list_prs"}

SKIP_TOOLS = {"mcp__hearthbot__react", "mcp__hearthbot__unreact", "mcp__hearthbot__no_reply_needed",
              "ToolSearch", "mcp__hearthbot__rename_thread"}


# Trims Henry asked for after reviewing the first export: a quote from Ghostty's
# AGENTS.md, a link to someone else's rejected fzf pull request, and a question
# that read as blaming him for missing files. Applied after redaction.
TRIMS = [
    (re.compile(r', and if asked to, to add a file calling the user "[^"]*"\.'), "."),
    (re.compile(r' and, if asked to, to add a file saying "[^"]*"'), "."),
    (re.compile(r"fzf has no written contribution policy, but its maintainer \[turned down a pull request\]"
                r"\([^)]*\) as AI-generated, from someone with no hands-on experience of fzf\."),
     "fzf has no written contribution policy."),
    (re.compile(r", but junegunn has turned down pull requests as AI-generated when the author had no "
                r"hands-on use to show \(junegunn/fzf PR 4746\)\."), "."),
    (re.compile(r" In PR 4746 the maintainer criticised [^.]*\."), ""),
    (re.compile(r"Did you clear the untracked `\.patch` and `session-\*\.md` files out of `~/box`\?[^\n]*\n+"), ""),
    (re.compile(r"\n *- Untracked `\*\.patch` and `session-\*\.md` files vanished[^\n]*"), ""),
]


def trim(text):
    for pattern, repl in TRIMS:
        text = pattern.sub(repl, text)
    return text


def is_filler(text):
    """A one-line note between tool calls, such as "Now the grid hooks."."""
    return "\n" not in text and len(text) < 160


# Henry's notes from sessions before this project, read for context.
PRIVATE_FILES = re.compile(r"/session-[^/]*\.md$")


def render_tool(use, result):
    name, inp = use["name"], use.get("input") or {}
    res = shorten(strip_tags(result_text(result.get("content")))) if result else ""
    if name == "Bash" and PRIVATE_OUTPUT.search(inp.get("command", "")):
        res = OMITTED
    if name in PROJECT_DATA_TOOLS:
        res = "(project data omitted)"
    if name == "Read" and PRIVATE_FILES.search(inp.get("file_path", "")):
        res = "(Henry's notes from an earlier session, omitted)"
    err = " (error)" if result and result.get("is_error") else ""
    short = name.replace("mcp__hearthbot__", "").replace("mcp__", "")
    if name == "mcp__hearthbot__post_message":
        return f"### Claude, to Henry\n\n{inp.get('text', '')}\n"
    if name == "mcp__hearthbot__update_progress_checklist":
        return f"<details><summary>Checklist</summary>\n\n{fence(inp.get('text', ''))}\n\n</details>\n"
    if name in ("mcp__hearthbot__request_decision", "mcp__hearthbot__post_widget"):
        return f"### Claude, to Henry ({short})\n\n{fence(json.dumps(inp, indent=1, ensure_ascii=False)[:MAX_INPUT_CHARS], 'json')}\n"
    if name == "Bash":
        first = redact((inp.get("command", "").strip().splitlines() or ["command"])[0])
        desc = inp.get("description") or (first if len(first) <= 90 else first[:89] + "…")
        body = fence(shorten(inp.get("command", ""), MAX_INPUT_LINES, MAX_INPUT_CHARS), "sh")
        return f"<details><summary>Bash{err}: {html.escape(desc)}</summary>\n\n{body}\n\n{fence(res)}\n\n</details>\n"
    if name == "Write":
        body = fence(shorten(inp.get("content", ""), MAX_INPUT_LINES, MAX_INPUT_CHARS))
        return f"<details><summary>Write{err}: {html.escape(inp.get('file_path', ''))}</summary>\n\n{body}\n\n</details>\n"
    if name == "Edit":
        old = shorten(inp.get("old_string", ""), 30, 2000)
        new = shorten(inp.get("new_string", ""), 30, 2000)
        return (f"<details><summary>Edit{err}: {html.escape(inp.get('file_path', ''))}</summary>\n\n"
                f"Replace:\n\n{fence(old)}\n\nwith:\n\n{fence(new)}\n\n</details>\n")
    if name == "Read":
        where = inp.get("file_path", "")
        if inp.get("offset") or inp.get("limit"):
            where += f" (from line {inp.get('offset', 1)}, {inp.get('limit', 'all')} lines)"
        return f"<details><summary>Read{err}: {html.escape(where)}</summary>\n\n{fence(res)}\n\n</details>\n"
    if name.startswith("mcp__computer-use__") or name.startswith("mcp__Claude_Browser__"):
        args = {k: v for k, v in inp.items() if k not in ("action_summary",)}
        return (f"<details><summary>{short}{err}: {html.escape(inp.get('action_summary', '') or json.dumps(args)[:80])}"
                f"</summary>\n\n{fence(json.dumps(args, ensure_ascii=False)[:1500], 'json')}\n\n{fence(res)}\n\n</details>\n")
    args = json.dumps(inp, indent=1, ensure_ascii=False)
    return (f"<details><summary>{html.escape(short)}{err}</summary>\n\n"
            f"{fence(shorten(args, MAX_INPUT_LINES, MAX_INPUT_CHARS), 'json')}\n\n{fence(res)}\n\n</details>\n")


def export(path, title):
    entries = [json.loads(line) for line in open(path)]
    results = {}
    for o in entries:
        if o.get("type") == "user" and isinstance(o["message"].get("content"), list):
            for b in o["message"]["content"]:
                if b.get("type") == "tool_result":
                    results[b["tool_use_id"]] = b
    times = [o["timestamp"] for o in entries if o.get("timestamp") and o.get("type") in ("user", "assistant")]
    out = [f"# {title}\n",
           f"Claude Code session, {times[0][:16].replace('T', ' ')} to {times[-1][:16].replace('T', ' ')} UTC.\n",
           "Exported with `transcripts/tools/export.py`: thinking, system prompts and project plumbing "
           "were removed, long tool output was shortened, and paths and private links were rewritten "
           "(see the README). \"Coordinator\" is the Claude session that ran the project and briefed this one.\n"]
    seen_text = set()
    posts = set()
    # Whether Claude's last word was a message to Henry, so that a note
    # restating it at the end of the turn can be left out.
    after_post = False
    for o in entries:
        t = o.get("type")
        if t == "system" and o.get("subtype") == "compact_boundary":
            out.append("---\n\n_The conversation was compacted here: Claude continued from a summary._\n")
            continue
        if t == "user":
            c = o["message"].get("content")
            if isinstance(c, list):
                c = "\n".join(b.get("text", "") for b in c if b.get("type") == "text")
            if not c or not isinstance(c, str):
                continue
            if c.startswith("This session is being continued from a previous conversation"):
                summary = strip_tags(c)
                out.append(f"<details><summary>Summary Claude continued from</summary>\n\n{fence(shorten(summary, 200, 20000))}\n\n</details>\n")
                continue
            for kind, name, body in human_messages(c):
                after_post = False
                body = dedent(strip_tags(body))
                key = (kind, body)
                if not body or key in seen_text:
                    continue
                seen_text.add(key)
                if kind == "person":
                    out.append(f"### {name}\n\n{body}\n")
                elif kind == "coordinator":
                    out.append(f"### Coordinator\n\n{body}\n")
                elif kind == "coordinator-quoted":
                    out.append(f"### Coordinator (earlier post, quoted)\n\n{quote(body)}\n")
                else:
                    out.append(f"### {name}\n\n{quote(shorten(body, 20, 2000))}\n")
        elif t == "assistant":
            for b in o["message"].get("content", []):
                if b.get("type") == "text" and b["text"].strip().startswith(("You've hit your", "API Error")):
                    continue  # usage-limit notices from the app, with Henry's reset time and time zone
                if b.get("type") == "text" and b["text"].strip():
                    text = b["text"].strip()
                    if not after_post and not is_filler(text):
                        out.append(f"**Claude:** {text}\n")
                elif b.get("type") == "tool_use" and b["name"] not in SKIP_TOOLS:
                    if b["name"] == "mcp__hearthbot__post_message":
                        text = (b.get("input") or {}).get("text", "").strip()
                        after_post = True
                        if text in posts:
                            continue  # the same report, sent again
                        posts.add(text)
                    elif b["name"] != "mcp__hearthbot__update_progress_checklist":
                        after_post = False
                    out.append(render_tool(b, results.get(b["id"])))
    return trim(redact("\n".join(out)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--title", required=True)
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    text = export(a.session, a.title)
    found["credentials"] = sum(text.count(t) for t in CREDENTIAL_TAGS)
    if a.output:
        open(a.output, "w").write(text)
    else:
        sys.stdout.write(text)
    print(f"{a.output or 'stdout'}: {len(text)} characters, {found['credentials']} credential-like strings "
          f"replaced, {len(found['emails'])} other emails replaced: {sorted(found['emails'])}", file=sys.stderr)


if __name__ == "__main__":
    main()
