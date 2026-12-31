#!/bin/sh
# Run a script in a FreeCAD that nobody sees and that shares nothing with yours:
#   hidden_freecad.sh <script.py> [seconds]
# Own home folder, own D-Bus, own (virtual) screen. The screen is a KWin without
# a monitor, with an X server in it, so tests can send real mouse events (XTEST).
# TRYOUT_WORK = work folder (default: a new temp folder). Only one FreeCAD runs.
set -u
SCRIPT=$(realpath "$1"); LIMIT=${2:-75}
HERE=$(dirname "$(realpath "$0")")
python3 - "$SCRIPT" "$HERE"/*.py "$HERE"/../*.py "$HERE"/../tryout/*.py <<'PY' || exit 2
import sys
for f in sys.argv[1:]:
    compile(open(f).read(), f, "exec")
PY
WORK=${TRYOUT_WORK:-$(mktemp -d)}; mkdir -p "$WORK/home" "$WORK/run" "$WORK/out"; chmod 700 "$WORK/run"; rm -f "$WORK/out/log.txt"
mkdir -p "$WORK/home/Mod"; ln -sfn "$(dirname "$HERE")" "$WORK/home/Mod/TryOut"  # "installed" for this FreeCAD only
FREE=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
[ "$FREE" -lt 1500 ] && { echo "only $FREE MB memory available, need 1500: try later"; exit 3; }
pgrep -x "freecad|FreeCAD" >/dev/null && { echo "a FreeCAD is already running: only one at a time"; exit 4; }
D=${TRYOUT_DISPLAY:-77}
[ -e "/tmp/.X11-unix/X$D" ] && { echo "display :$D is in use"; exit 5; }
cat > "$WORK/inner.sh" <<IN
Xwayland :$D -geometry 1600x1000 -noreset >"$WORK/xwayland.log" 2>&1 & X=\$!
for i in 1 2 3 4 5 6 7 8 9 10; do [ -e /tmp/.X11-unix/X$D ] && break; sleep 0.5; done
DISPLAY=:$D QT_QPA_PLATFORM=xcb timeout -k 5 $LIMIT freecad "$SCRIPT"
echo "freecad ended with \$?"; cat "$WORK/out/log.txt" 2>/dev/null
kill \$X
IN
env -i PATH="$PATH" LANG=C.UTF-8 USER="$USER" HOME="$WORK/home" XDG_RUNTIME_DIR="$WORK/run" \
  XDG_CONFIG_HOME="$WORK/home/.config" XDG_DATA_HOME="$WORK/home/.local/share" XDG_CACHE_HOME="$WORK/home/.cache" \
  FREECAD_USER_HOME="$WORK/home" TRYOUT_ADDON="$(dirname "$HERE")" TRYOUT_OUT="$WORK/out" TRYOUT_ARG="${TRYOUT_ARG:-}" TRYOUT_ONLY="${TRYOUT_ONLY:-}" \
  PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
  dbus-run-session -- kwin_wayland --virtual --width 1600 --height 1000 --socket tryout-wl --no-lockscreen \
  --no-global-shortcuts --no-kactivities --exit-with-session "/bin/sh $WORK/inner.sh" 2>"$WORK/err.log"
