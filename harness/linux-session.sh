#!/bin/sh
# Run a command in a headless desktop session with an accessibility bus:
# its own D-Bus session, an X server (Xvfb) and the AT-SPI bus. GTK apps
# started inside it show up on the bus, so harness/atspi_tree.py can read
# them without a screen, a screen reader or the user's own session.
#
#   harness/linux-session.sh sh -c 'ghostty -e python3 demo/list.py & python3 harness/atspi_tree.py'
#
# Needs Xvfb, dbus-run-session and at-spi2-core (Fedora: xorg-x11-server-Xvfb,
# dbus-daemon, at-spi2-core).
set -eu

if [ -z "${LINUX_SESSION_INNER:-}" ]; then
  LINUX_SESSION_INNER=1 exec dbus-run-session -- "$0" "$@"
fi

display=:$(( (($$ % 400)) + 100 ))
Xvfb "$display" -screen 0 1280x800x24 -nolisten tcp >/dev/null 2>&1 &
xvfb=$!
trap 'kill $xvfb 2>/dev/null || true' EXIT INT TERM
export DISPLAY="$display"
export GDK_BACKEND=x11
export GTK_A11Y=atspi
# Ask toolkits to talk to the bus, as a desktop with a screen reader would.
export GNOME_ACCESSIBILITY=1

for _ in $(seq 50); do
  [ -e "/tmp/.X11-unix/X${display#:}" ] && break
  sleep 0.1
done

/usr/libexec/at-spi-bus-launcher --launch-immediately >/dev/null 2>&1 &
sleep 0.5
# The bus can fail to start the registry itself (SELinux on Fedora), so
# start it here.
/usr/libexec/at-spi2-registryd >/dev/null 2>&1 &
sleep 0.5

"$@"
