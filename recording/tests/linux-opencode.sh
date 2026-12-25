#!/bin/bash
# linux-opencode.sh: builds opencode and the patched OpenTUI in the Linux VM, in ~/matrix/src
set -e; M=~/matrix; cd $M; export PATH=$M/bun:$M/zig:$PATH
if [ ! -x zig/zig ]; then cd dl; curl -sSLO https://ziglang.org/download/0.17.1/zig-aarch64-linux-0.17.1.tar.xz; curl -sS https://ziglang.org/download/index.json | python3 -c 'import json,sys,hashlib; j=json.load(sys.stdin)["0.17.1"]["aarch64-linux"]; h=hashlib.sha256(open("zig-aarch64-linux-0.17.1.tar.xz","rb").read()).hexdigest(); sys.exit(0 if h==j["shasum"] else "zig checksum wrong")'; tar xJf zig-aarch64-linux-0.17.1.tar.xz; mv zig-aarch64-linux-0.17.1 ../zig; cd ..; fi
zig version
(cd src/typescript && npm install --ignore-scripts --no-audit --no-fund >/dev/null && npm run build)
cd src/opentui-osc508; bun install --frozen-lockfile; cd packages/core; nice bun run prepare:native; nice bun scripts/build.ts --native; nice bun scripts/build.ts --lib --local-native
cd $M/src/opencode-osc508; bun install; echo OPENCODE READY
