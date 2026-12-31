#!/bin/sh
# The workbench Try out over restarts: six starts of FreeCAD with the same settings folder,
# with a normal quit and with a kill in Try out. Needs no arguments; ends with 0 when all is well.
HERE=$(dirname "$(realpath "$0")")
mkdir -p "${TRYOUT_WORK:=/tmp}"
TRYOUT_WORK=$(mktemp -d "$TRYOUT_WORK/restart.XXXXXX") || exit 2; export TRYOUT_WORK  # always a new one
BAD=0
for STEP in arrange normal after_quit after_kill started_in started_in_again; do
  # as the last FreeCAD left it: FreeCAD changes it while it starts
  [ -e "$TRYOUT_WORK/home/user.cfg" ] && cp "$TRYOUT_WORK/home/user.cfg" "$TRYOUT_WORK/out/found.cfg"
  TRYOUT_ARG=$STEP "$HERE/hidden_freecad.sh" "$HERE/test_restart.py" 40 > "$TRYOUT_WORK/$STEP.txt" </dev/null
  grep -aE "^(ok|FAIL|---|      |quits|is killed|freecad ended|a FreeCAD|only|display)|Error|checks" "$TRYOUT_WORK/$STEP.txt"
  grep -aq " 0 failed" "$TRYOUT_WORK/$STEP.txt" || BAD=1
done
[ $BAD = 0 ] && echo "ALL GOOD" || echo "SOMETHING FAILED"
exit $BAD
