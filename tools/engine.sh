# Sourced by the other scripts: selects the container engine.
#
# CONTAINER_ENGINE names the engine (docker, podman, or wslc). If it is not set, the first
# of these that is installed is used.

if [ -z "${CONTAINER_ENGINE:-}" ]; then
    for engine in docker podman wslc; do
        if command -v "$engine" > /dev/null 2>&1; then
            CONTAINER_ENGINE=$engine
            break
        fi
    done
fi

if [ -z "${CONTAINER_ENGINE:-}" ]; then
    echo "error: no container engine found (docker, podman, or wslc); set CONTAINER_ENGINE" >&2
    exit 1
fi

# All images of the study are named ptstate/<name>.
IMAGE_PREFIX=ptstate

# Options of "run" that make a container run as the calling user, so that the files that it writes into
# mounted directories belong to that user. Rootless Podman maps the calling user to the root of the
# container unless told to keep the IDs.
RUN_AS_USER="-u $(id -u):$(id -g)"
if [ "$CONTAINER_ENGINE" = podman ] && [ "$(id -u)" -ne 0 ]; then
    RUN_AS_USER="--userns=keep-id $RUN_AS_USER"
fi
