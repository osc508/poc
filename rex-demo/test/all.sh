#!/bin/sh
# All tests, without a model. HX and LAZYGIT say which Helix and lazygit to use. Needs Bun.
cd "$(dirname "$0")" || exit 1
d=$(mktemp -d); bad=0
go() { n=$1; shift; "$@" > "$d/$n" 2>&1 || echo "$n" >> "$d/failed"; }
go filter python3 filter_test.py; go plugin bun plugin_test.ts
go lazygit python3 lazygit_test.py & go helix-a env ONE_UNDO=1 python3 helix_test.py a & go helix-b env ONE_UNDO=1 python3 helix_test.py b & wait
go helix-c env ONE_UNDO=1 python3 helix_test.py c & go helix-c-plain python3 helix_test.py c & go helix-d env ONE_UNDO=1 python3 helix_test.py d & wait
for f in filter plugin lazygit helix-a helix-b helix-c helix-c-plain helix-d; do echo "== $f"; grep -E "^(FAIL|     |Trace|[A-Za-z]*Error|There is)|passed|failed" "$d/$f"; done
[ -e "$d/failed" ] && { echo "Failed: $(tr '\n' ' ' < "$d/failed")(all output is in $d)"; exit 1; }
echo "All tests passed."
