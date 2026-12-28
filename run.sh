#!/bin/bash
# Tests and builds the port, then runs Grove's own e2e suite against it.
#   GO_REPO: the Go checkout (default ../grove)
#   FUZZ: how long to fuzz each target (default 10s)
set -euo pipefail; cd "$(dirname "$0")"
export PATH="$HOME/.local/blood:$PATH"; out=$PWD/build; go=${GO_REPO:-../grove}; mkdir -p "$out"
rm -rf "$out/alias"  # older runs left a symlink there, which blood refuses to load
blood pkg fetch; blood check; blood test
echo "--- fuzzing"; blood test src/fuzz_tests.blood --fuzz "${FUZZ:-10s}"
blood build -o "$out/bwd"
# Grove's tests expect a program called gw, so they get bwd through an alias of that name.
mkdir -p "$out/alias"; ln -f "$out/bwd" "$out/alias/gw"
echo "--- Go e2e suite against bwd"
(cd "$go" && GW_BIN="$out/alias/gw" go test ./e2e -count=1 -timeout 5m)
