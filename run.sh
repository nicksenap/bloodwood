#!/bin/bash
# Tests and builds the port, then compares it with the Go gw. Pass --bench for timings.
#   GO_REPO: the Go checkout (default ../grove)
set -euo pipefail; cd "$(dirname "$0")"
export PATH="$HOME/.local/blood:$PATH"; out=$PWD/build; go=${GO_REPO:-../grove}; mkdir -p "$out"
rm -rf "$out/alias"  # older runs left a symlink there, which blood refuses to load
blood pkg fetch; blood check; blood test
blood build -o "$out/bwd"
# Grove's tests expect a program called gw, so they get bwd through an alias of that name.
mkdir -p "$out/alias"; ln -f "$out/bwd" "$out/alias/gw"; alias=$out/alias/gw
# The version keeps Go's "newer version" notice, which the port leaves out, from showing up as a difference.
(cd "$go" && go build -ldflags '-s -w -X github.com/nicksenap/grove/cmd.Version=999.0.0' -o "$out/gw-go" ./cmd/gw)
echo "--- Go e2e suite against bwd"
(cd "$go" && GW_BIN="$alias" go test ./e2e -count=1 -timeout 5m)
echo "--- step-by-step scenarios"; python3 -u parity/scenario.py "$out/gw-go" "$alias"
echo "--- read-only commands"; python3 -u parity/parity.py "$out/gw-go" "$alias" "$@"
