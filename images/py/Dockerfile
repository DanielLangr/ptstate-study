# Python image of the study: expands the configuration matrix, checks the runs, and runs the analysis,
# so that the host needs only a container engine. Packages come from the pinned snapshot of the base.

ARG BASE=ptstate/base
FROM ${BASE}
ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        python3=3.14.3-0ubuntu2 \
        python3-yaml=6.0.3-1build1 \
        python3-numpy=1:2.3.5+ds-3ubuntu1 \
        python3-pandas=2.3.3+dfsg-3ubuntu1 \
        python3-matplotlib=3.10.7+dfsg1-2build1 \
        xz-utils=5.8.3-1ubuntu0.1 \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

ENV MPLCONFIGDIR=/tmp/matplotlib PYTHONDONTWRITEBYTECODE=1

LABEL org.opencontainers.image.source="https://github.com/DanielLangr/ptstate-study" \
      org.opencontainers.image.licenses="MIT" \
      study.image="py"
