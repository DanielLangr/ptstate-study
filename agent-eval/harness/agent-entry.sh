#!/bin/sh
# Entry point of the agent image: gives the calling user and group ID a name (the container runs with
# the IDs of the host user, which the image does not know), then runs the command.
if ! getent group "$(id -g)" > /dev/null 2>&1; then
    echo "agent:x:$(id -g):" >> /etc/group
fi
if ! getent passwd "$(id -u)" > /dev/null 2>&1; then
    echo "agent:x:$(id -u):$(id -g):agent:${HOME:-/home/agent}:/bin/bash" >> /etc/passwd
fi
exec "$@"
