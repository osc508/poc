#!/bin/sh
# Builds keys.c and the Linux kernel's nconf, unmodified, against ncurses-osc508.
# Usage: build.sh [ncurses build folder]. Needs ~/osc508/linux-main, with scripts/ and every Kconfig.
set -e
root=${OSC508_ROOT:-$HOME/osc508}
build=${1:-$root/ncurses-osc508/build}
here=$(cd "$(dirname "$0")" && pwd)
k=$root/linux-main/scripts/kconfig
flags="-g -D_DARWIN_C_SOURCE -D_GNU_SOURCE -DNCURSES_WIDECHAR=1 -I$build/install/include/ncursesw -I$build/install/include -L$build/install/lib"
mkdir -p "$build/nconf/tools"
cd "$build/nconf"
cc $flags "$here/keys.c" -lmenuw -lncursesw -o keys
bison -o parser.tab.c --defines=parser.tab.h -t -l "$k/parser.y"
flex -olexer.lex.c -L "$k/lexer.l"
cc -O1 $flags -I"$k" -I. -I"$root/linux-main/scripts/include" "$k"/nconf.c "$k"/nconf.gui.c "$k"/confdata.c \
	"$k"/expr.c "$k"/menu.c "$k"/mnconf-common.c "$k"/preprocess.c "$k"/symbol.c "$k"/util.c \
	parser.tab.c lexer.lex.c -lmenuw -lpanelw -lncursesw -o nconf
# The kernel doesn't know the Mac's assembler and linker, so these answer its questions about them.
cat >tools/cc <<'EOF'
#!/bin/sh
case "$*" in *-Wa,--version*) echo "GNU assembler (GNU Binutils) 2.42"; exit 0 ;; esac
exec /usr/bin/cc "$@"
EOF
cat >tools/ld <<'EOF'
#!/bin/sh
echo "GNU ld (GNU Binutils) 2.42"
EOF
chmod +x tools/cc tools/ld
