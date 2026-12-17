#!/bin/sh
# Re-derives processed/ of an existing result directory from its raw.tar.xz with the current
# tools/check.py (after a change of the checker; the raw output is never changed).
#
# Usage: tools/recheck.sh results/<experiment>/<run>   (engine as in tools/engine.sh)
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
rdir=$(cd "$1" && pwd)
. "$root/tools/engine.sh"
[ -f "$rdir/raw.tar.xz" ] || { echo "no raw.tar.xz in $rdir" >&2; exit 1; }
"$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp -v "$root:/study:ro" -v "$rdir:/out" "$IMAGE_PREFIX/py" \
    sh -c 'set -e; tmp=$(mktemp -d); tar -xJf /out/raw.tar.xz -C "$tmp"; cp /out/configs.json "$tmp/";
           python3 /study/tools/check.py "$tmp"; rm -rf /out/processed; cp -r "$tmp/processed" /out/; rm -rf "$tmp"'
