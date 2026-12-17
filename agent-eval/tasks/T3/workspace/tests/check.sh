#!/bin/sh
# Smoke test of the batch front end: the sum of 2 * x + 1 over x = 0, ..., n-1 is n * n.
set -eu
batch=$1
for threads in 1 4; do
    out=$("$batch" 1000 "$threads")
    if [ "$out" != "sum=1000000" ]; then
        echo "batch 1000 $threads: expected sum=1000000, got: $out" >&2
        exit 1
    fi
done
echo "batch: ok"
