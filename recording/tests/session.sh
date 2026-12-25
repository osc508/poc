#!/bin/bash
# session.sh CMD...: runs CMD in a GNOME desktop of its own inside the VM, with
# a virtual 1920x1080 screen, a silent sound card (sink "demo") and Orca.
# Nothing is shown or heard on the Mac. Needs gnome-shell, orca, wireplumber,
# pipewire-pulseaudio, speech-dispatcher and espeak-ng.
# RATE is Orca's speech rate (0-100, its default is 50); OUT gets the logs.
set -u
if [ -z "${DEMO_INNER:-}" ]; then
  home=$(mktemp -d /tmp/demo.XXXX)
  mkdir -m 700 "$home/run"; mkdir -p "$home"/{config,cache,data,state}
  export XDG_RUNTIME_DIR=$home/run XDG_CONFIG_HOME=$home/config XDG_CACHE_HOME=$home/cache \
    XDG_DATA_HOME=$home/data XDG_STATE_HOME=$home/state DEMO_HOME=$home DEMO_INNER=1
  unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS
  # Everything lives in a process namespace of its own, so nothing is left behind.
  unshare --user --map-current-user --pid --fork --kill-child --mount-proc dbus-run-session -- "$0" "$@" 2> >(grep -v 'dbus\|portal\|^$' >&2)
  status=$?; rm -rf "$home"; exit $status
fi
OUT=${OUT:-/tmp/demo-out}; mkdir -p "$OUT"; export OUT
export GTK_A11Y=atspi XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_TYPE=wayland LANG=en_US.UTF-8
mkdir -p "$XDG_CONFIG_HOME/pipewire/pipewire.conf.d"
cat >"$XDG_CONFIG_HOME/pipewire/pipewire.conf.d/demo.conf" <<'C'
context.objects = [ { factory = adapter args = {
  factory.name = support.null-audio-sink node.name = demo media.class = Audio/Sink
  audio.position = [ FL FR ] monitor.channel-volumes = true } } ]
C
pipewire >"$OUT/pipewire.log" 2>&1 &
sleep 0.5; wireplumber >"$OUT/wireplumber.log" 2>&1 &
pipewire-pulse >"$OUT/pulse.log" 2>&1 &
sleep 1
gsettings set org.gnome.desktop.interface toolkit-accessibility true
gsettings set org.gnome.desktop.interface color-scheme prefer-dark
[ -n "${RATE:-}" ] && for v in default uppercase hyperlink system; do
  gsettings set org.gnome.Orca.Voice:/org/gnome/orca/default/voice-sets/primary/$v/ rate "$RATE"
  gsettings set org.gnome.Orca.Voice:/org/gnome/orca/default/voice-sets/primary/$v/ volume 6.0  # 10 clips
done
gsettings set org.gnome.shell welcome-dialog-last-shown-version 999
gsettings set org.gnome.desktop.session idle-delay 0
gsettings set org.gnome.desktop.background picture-options none
gsettings set org.gnome.desktop.background primary-color '#5e2750'
gnome-shell --headless --no-x11 --wayland-display wayland-demo --virtual-monitor 1920x1080 >"$OUT/shell.log" 2>&1 &
export WAYLAND_DISPLAY=wayland-demo
for _ in $(seq 100); do [ -S "$XDG_RUNTIME_DIR/wayland-demo" ] && break; sleep 0.1; done
sleep 3
/usr/libexec/at-spi-bus-launcher --launch-immediately >/dev/null 2>&1 &
sleep 0.5; /usr/libexec/at-spi2-registryd >/dev/null 2>&1 &
sleep 0.5
gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>' >/dev/null
orca --debug-file="$OUT/orca.log" >"$OUT/orca.err" 2>&1 &
sleep 3
sleep 1
"$@"
