# Agent image of the evaluation: the environment in which the coding agent works on a task.
#
# It is the GCC toolchain of the study (GCC 15 with libgomp) plus the agent CLI (Claude Code) at a
# pinned version, and git. oneTBB, which the toolchain image contains for the experiments, is removed:
# the agent sees GCC with libgomp only, while the grading uses all toolchains and oneTBB.
#
# The CLI is the official binary for Linux x86-64, taken from the package
# @anthropic-ai/claude-code-linux-x64 of the npm registry at the pinned version and verified by its
# SHA-512 checksum (the "integrity" value of the registry, in hexadecimal form).
#
# The container is run with the user and group ID of the calling user (as all containers of the study),
# so that the files written into the mounted workspace belong to that user; the entry point gives this ID
# a passwd entry. Build context: this directory (agent-eval/harness).

ARG GCC=ptstate/gcc-15

FROM ${GCC} AS cli
ARG DEBIAN_FRONTEND=noninteractive
ARG CLAUDE_CODE_VERSION=2.1.312
ARG CLAUDE_CODE_SHA512=a23e791cbf6e6ac2d6cf29b97993600bcc729343741f8870f1674dd03783b8096aba1b367788619105597112af25aac1077ec853d6db1065d9c2dba1b1ec7a11
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl=8.18.0-1ubuntu2.8 \
 && curl -fsSL -o /tmp/cli.tgz \
        "https://registry.npmjs.org/@anthropic-ai/claude-code-linux-x64/-/claude-code-linux-x64-${CLAUDE_CODE_VERSION}.tgz" \
 && echo "${CLAUDE_CODE_SHA512}  /tmp/cli.tgz" | sha512sum -c - \
 && tar -xzf /tmp/cli.tgz -C /tmp package/claude \
 && install -m 0755 /tmp/package/claude /opt/claude

FROM ${GCC}
ARG DEBIAN_FRONTEND=noninteractive
ARG CLAUDE_CODE_VERSION=2.1.312

RUN apt-get update \
 && apt-get purge -y libtbb-dev \
 && apt-get autoremove -y --purge \
 && ! dpkg -l | grep -q '^ii  libtbb' \
 && apt-get install -y --no-install-recommends git=1:2.53.0-1ubuntu1.2 \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

# The usual names of the compilers, as a developer would type them.
RUN ln -s /usr/bin/g++-15 /usr/local/bin/g++ \
 && ln -s /usr/bin/g++-15 /usr/local/bin/c++ \
 && ln -s /usr/bin/gcc-15 /usr/local/bin/gcc \
 && ln -s /usr/bin/gcc-15 /usr/local/bin/cc

COPY --from=cli /opt/claude /usr/local/bin/claude
COPY agent-entry.sh /usr/local/bin/agent-entry

# Any user and group ID can get a name (entry point) and has a home directory; git works in a mounted
# workspace and can commit.
RUN chmod 0755 /usr/local/bin/agent-entry \
 && chmod 0666 /etc/passwd /etc/group \
 && mkdir -p /home/agent /work \
 && chmod 1777 /home/agent /work \
 && git config --system user.name agent \
 && git config --system user.email agent@localhost \
 && git config --system safe.directory '*' \
 && git config --system init.defaultBranch main

ENV HOME=/home/agent \
    DISABLE_AUTOUPDATER=1
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/agent-entry"]

LABEL org.opencontainers.image.source="https://github.com/DanielLangr/ptstate-study" \
      org.opencontainers.image.licenses="MIT" \
      study.image="agent" \
      study.agent-cli="claude-code ${CLAUDE_CODE_VERSION}"
