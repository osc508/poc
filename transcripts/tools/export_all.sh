#!/bin/sh
# Re-export the proof-of-concept sessions. Session files are Henry's, under
# ~/.claude/projects; the list below is which session became which transcript.
set -e
cd "$(dirname "$0")/../.."
P="${CLAUDE_PROJECTS:-$HOME/.claude/projects/-Users-henrycatalinismith-box}"
while IFS='|' read -r id name title; do
  [ -n "$id" ] || continue
  python3 transcripts/tools/export.py "$P/$id.jsonl" --title "$title" -o "transcripts/$name.md"
done <<'LIST'
de4fa514-c7ad-4fbd-8c9a-2e0a047f1bd1|2026-12-19-box|Box, the first terminal implementation
68bd7ff4-e690-4df9-afe5-4ba3d8839060|2026-12-19-lazygit|lazygit and the Go library
35782234-f1d1-477b-bb7c-003ea1a8bf7b|2026-12-19-ghostty|Ghostty
b91cee63-d40e-46ee-99c6-ced61b480e41|2026-12-19-fzf|fzf
3d2a318e-e1f9-47a9-aa23-bd6d2c6cac7c|2026-12-19-atuin|atuin and the Rust library
22239ad6-697c-4655-9f8c-aeb33c9ebd53|2026-12-20-kitty|kitty
fb01b8dd-e145-48d0-9f39-fbc9648f3860|2026-12-20-opencode|opencode, OpenTUI and the TypeScript library
97e97354-0dfd-44a6-a397-5b5b4c0315a3|2026-12-20-zellij|zellij
c43a5fdb-ca21-437c-80b9-12b866cd4468|2026-12-21-bounds|Bounds in every proof of concept
LIST
python3 transcripts/tools/scan.py transcripts/*.md > /dev/null
