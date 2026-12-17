#!/bin/sh
# Checks a toolchain image: compiles and runs toolchains/smoke.cpp in it and prints the
# versions of the compiler and of the libraries used at run time.
#
# Usage: tools/check-toolchain.sh TOOLCHAIN...
#
# The exit status is nonzero if the smoke test fails in any of the toolchains.

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/tools/engine.sh"

if [ $# -eq 0 ]; then
    echo "usage: $0 TOOLCHAIN..." >&2
    exit 2
fi

status=0
for name in "$@"; do
    echo "== checking $IMAGE_PREFIX/$name"
    # The source is passed on the standard input, so no host directory needs to be mounted.
    "$CONTAINER_ENGINE" run --rm -i "$IMAGE_PREFIX/$name" sh -c '
        set -e
        cat > /tmp/smoke.cpp
        $CXX -std=c++17 -O2 -Wall -Wextra $OPENMP_FLAGS -pthread /tmp/smoke.cpp -o /tmp/smoke
        /tmp/smoke
        echo "shared libraries:"
        ldd /tmp/smoke | awk "/=>/ {print \$3}" | while read -r lib; do
            printf "  %-45s %s\n" "$lib" "$(dpkg-query -S "$lib" 2>/dev/null | cut -d: -f1 |
                xargs -r dpkg-query -W -f "\${Package} \${Version}")"
        done
    ' < "$root/toolchains/smoke.cpp" || status=1
done
exit $status
