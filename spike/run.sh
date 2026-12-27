#!/bin/bash
# Builds the spike and exercises each probe.
set -u; cd "$(dirname "$0")/.."; S=$(mktemp -d)/spike
blood build gw.spike.main -o "$S" || exit 1
echo "--- stream"; "$S" hook 'echo a; sleep 1; echo b >&2; exit 3' 5000 2>&1 | while read -r l; do echo "$(date +%s) $l"; done
echo "--- timeout kills grandchild"
time "$S" hook 'echo start; sleep 47 & sleep 47' 500; pgrep -fl 'sleep 47' || echo "no orphans"
echo "--- 200 concurrent locked bumps"
D=$(mktemp -d); for i in $(seq 200); do "$S" bump "$D" & done; wait; cat "$D/count"; echo; ls "$D"
echo "--- exec keeps pid"
sh -c "echo shell \$\$; exec $S exec /bin/sh -c 'echo same \$\$ dir=\$GROVE_DIR; exit 7'"; echo "rc=$?"
echo "--- pick"; python3 spike/pick_test.py "$S"
ls -la "$S"; otool -L "$S"
