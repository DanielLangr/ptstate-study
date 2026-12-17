#!/bin/sh
# Builds the base image and the toolchain images.
#
# Usage: tools/build-toolchains.sh [TOOLCHAIN...]
#
# Without arguments, all toolchains in toolchains/ are built. The base image is always built
# first, since the toolchain images are derived from it.

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/tools/engine.sh"

if [ $# -eq 0 ]; then
    set -- $(cd "$root/toolchains" && ls -d */ | tr -d / | grep -v '^base$')
fi

for name in base "$@"; do
    dir="$root/toolchains/$name"
    if [ ! -f "$dir/Dockerfile" ]; then
        echo "error: no such toolchain: $name" >&2
        exit 1
    fi
    echo "== building $IMAGE_PREFIX/$name"
    if [ "$name" = base ]; then
        "$CONTAINER_ENGINE" build -t "$IMAGE_PREFIX/$name" "$dir"
    else
        "$CONTAINER_ENGINE" build -t "$IMAGE_PREFIX/$name" \
            --build-arg "BASE=$IMAGE_PREFIX/base" "$dir"
    fi
done
