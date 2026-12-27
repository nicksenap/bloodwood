#!/bin/bash
# Tests and builds the port, then compares it with the Go gw. Pass --bench for timings.
#   GO_REPO: the Go checkout (default ../grove)
set -euo pipefail; cd "$(dirname "$0")"
export PATH="$HOME/.local/blood:$PATH"; out=$PWD/build; go=${GO_REPO:-../grove}; mkdir -p "$out"
blood check; blood test
blood build -o "$out/gw"
(cd "$go" && go build -ldflags '-s -w' -o "$out/gw-go" ./cmd/gw)
echo "--- Go e2e suite against the Blood gw"
(cd "$go" && GW_BIN="$out/gw" go test ./e2e -count=1 -timeout 5m)
echo "--- step-by-step scenarios"; python3 -u parity/scenario.py "$out/gw-go" "$out/gw"
echo "--- read-only commands"; python3 -u parity/parity.py "$out/gw-go" "$out/gw" "$@"
