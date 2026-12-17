#!/bin/sh
# Builds the agent image ptstate/agent (see Dockerfile). The toolchain image ptstate/gcc-15 must exist
# (tools/build-toolchains.sh).
#
# Usage: agent-eval/harness/build-image.sh

set -eu

here=$(cd "$(dirname "$0")" && pwd)
. "$here/../../tools/engine.sh"

echo "== building $IMAGE_PREFIX/agent"
"$CONTAINER_ENGINE" build -t "$IMAGE_PREFIX/agent" "$here"
