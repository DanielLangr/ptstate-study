# Common base of all toolchain and runtime images of the study.
#
# The distribution is pinned twice, so that a rebuild gives the same packages:
#   - the base image by its digest,
#   - the package archive by a dated snapshot (https://snapshot.ubuntu.com).
# The snapshot must not be older than the base image.

ARG UBUNTU_DIGEST=sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
FROM docker.io/library/ubuntu@${UBUNTU_DIGEST}
# An ARG declared before FROM is not visible after it unless declared again (used by LABEL below).
ARG UBUNTU_DIGEST

ARG APT_SNAPSHOT=20261204T000000Z
ARG DEBIAN_FRONTEND=noninteractive

# The snapshot service requires HTTPS, and the base image has no CA certificates. They are
# therefore installed from the regular archive first (signed package indexes, as in the stock
# image) and then replaced by the versions from the snapshot. All packages of the base image
# are brought to the state of the snapshot, so that every image derived from this one has the
# same system libraries. The check before the cleanup fails if any installed package does not
# come from the snapshot.
RUN echo 'Acquire::Retries "5";' > /etc/apt/apt.conf.d/80retries \
 && apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && sed -i -E "s|^URIs: .*|URIs: https://snapshot.ubuntu.com/ubuntu/${APT_SNAPSHOT}|" \
        /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get update \
 && apt-get dist-upgrade -y --no-install-recommends \
 && apt-get install -y --allow-downgrades --no-install-recommends \
        "ca-certificates=$(apt-cache madison ca-certificates | awk 'NR==1 {print $3}')" \
        "openssl=$(apt-cache madison openssl | awk 'NR==1 {print $3}')" \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

LABEL org.opencontainers.image.source="https://github.com/DanielLangr/ptstate-study" \
      org.opencontainers.image.licenses="MIT" \
      study.ubuntu-digest="${UBUNTU_DIGEST}" \
      study.apt-snapshot="${APT_SNAPSHOT}"
