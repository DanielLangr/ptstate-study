# Helper image of the real-code tasks: fetches and prepares their third-party code (prepare.sh).
#
# It is the GCC toolchain of the study plus git, curl, and the Boost headers, all at pinned versions.
# Build context: this directory (agent-eval/real).

ARG GCC=ptstate/gcc-15
FROM ${GCC}
ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        curl=8.18.0-1ubuntu2.8 \
        git=1:2.53.0-1ubuntu1.2 \
        libboost-dev=1.90.0.1ubuntu3 \
        libboost1.90-dev=1.90.0-6ubuntu1 \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

LABEL org.opencontainers.image.source="https://github.com/DanielLangr/ptstate-study" \
      org.opencontainers.image.licenses="MIT" \
      study.image="real-prep"
