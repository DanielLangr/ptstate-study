#!/bin/sh
# Builds the helper images (images/): ptstate/runtime and ptstate/py.
#
# Usage: tools/build-images.sh
#
# The toolchain images must exist (tools/build-toolchains.sh), since the runtime image copies the Intel
# run-time libraries from ptstate/icx-2026.2 and builds the probe in ptstate/gcc-15.

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/tools/engine.sh"

echo "== building $IMAGE_PREFIX/runtime"
"$CONTAINER_ENGINE" build -t "$IMAGE_PREFIX/runtime" -f "$root/images/runtime/Dockerfile" "$root"
echo "== building $IMAGE_PREFIX/py"
"$CONTAINER_ENGINE" build -t "$IMAGE_PREFIX/py" "$root/images/py"
