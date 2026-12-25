#!/bin/bash
# linux-build.sh: builds every program for the Linux VM, in ~/matrix there. Nothing else in the VM is touched.
R=$(cd "$(dirname "$0")/../../.."; pwd); M=~/matrix; mkdir -p $M/{src,bin,log}; cd $M
sudo dnf -y -q install nodejs24 rust cargo uv ncurses-devel git >$M/log/dnf.log 2>&1; echo "dnf $?"
src(){ [ -d src/$1 ] || git clone -q --no-hardlinks $R/$1 src/$1; git -C src/$1 fetch -q origin 2>/dev/null; echo "$1 $(git -C src/$1 log -1 --format='%h %s')"; }
for r in atuin-osc508 zellij-osc508 molerat-osc508 dialog-osc508 posting-osc508 textual-osc508 textual-autocomplete-osc508 python rust crossterm-osc508 fzf-osc508 lazygit-osc508 go; do src $r; done
export NICE="nice -n 15" RUSTUP_TOOLCHAIN=
(cd src/fzf-osc508 && $NICE go build -o $M/bin/fzf . ) >log/fzf.log 2>&1; echo "fzf $?"
(cd src/lazygit-osc508 && $NICE go build -o $M/bin/lazygit . ) >log/lazygit.log 2>&1; echo "lazygit $?"
(mkdir -p src/dialog-osc508/build && cd src/dialog-osc508/build && ../configure --with-ncursesw --enable-nls=no --enable-widec && make -j3 && cp dialog $M/bin/) >log/dialog.log 2>&1; echo "dialog $?"
(uv venv -q --clear venv && uv pip install -q -p venv -e "src/textual-osc508[syntax]" -e src/textual-autocomplete-osc508 -e src/python -e src/posting-osc508) >log/posting.log 2>&1; echo "posting $?"
(cd src/molerat-osc508 && $NICE cargo build -j4 --example ratatui-pantry-osc508 --features osc508 && cp target/debug/examples/ratatui-pantry-osc508 $M/bin/) >log/molerat.log 2>&1; echo "molerat $?"
(cd src/atuin-osc508 && CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 $NICE cargo build -j4 --release -p atuin --features a11y && cp target/release/atuin $M/bin/) >log/atuin.log 2>&1; echo "atuin $?"
(cd src/zellij-osc508 && CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 $NICE cargo build -j4 --release && cp target/release/zellij $M/bin/) >log/zellij.log 2>&1; echo "zellij $?"
echo ALLDONE
