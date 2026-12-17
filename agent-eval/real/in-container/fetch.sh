#!/bin/sh
# Fetches the third-party code of the real-code tasks at the pinned versions and prepares it in /deps;
# runs in the image ptstate/real-prep (called by prepare.sh).
#
# Task R1, and the Boost headers (also used by R2):
#
#   /deps/su3lib            SU3lib at the pinned commit (the files of the commit, without .git)
#   /deps/wigxjpf-1.13      WIGXJPF from the release tarball (checked by its SHA-256), with
#                           lib/libwigxjpf.a built here once (C, -O3 -fPIC -g, GCC of the study)
#   /deps/headers.tar.gz    include/boost: the Boost headers of the pinned Ubuntu package;
#                           compat/quadmath.h: the header of GCC's libquadmath
#   /deps/VERSIONS          what was fetched and how it was built
#
# Task R2:
#
#   /deps/u3lib             u3lib at the pinned commit (the files of the commit, without .git)
#   /deps/libwignernj-0.7.0 libwignernj at the pinned commit (the files of the commit), with
#                           lib/libwignernj.so built here once (C99, -O3 -DNDEBUG -fPIC -g, GCC of the
#                           study)
#   /deps/eigen-3.4.0       Eigen at the pinned commit: Eigen/ (the headers) and its license files
#   /deps/VERSIONS-R2       what was fetched and how it was built
#
# Nothing is downloaded if /deps already holds these versions (one stamp for each of the two parts).

set -eu

. /real/versions.conf
stamp="su3lib $SU3LIB_COMMIT wigxjpf $WIGXJPF_SHA256 boost $(dpkg-query -W -f '${Version}' libboost1.90-dev)"
stamp_r2="u3lib $U3LIB_COMMIT libwignernj $WIGNERNJ_COMMIT eigen $EIGEN_COMMIT"

fetch_r1() {
    if [ -f /deps/.stamp ] && [ "$(cat /deps/.stamp)" = "$stamp" ]; then
        echo "== third-party code of R1 and the Boost headers are up to date"
        return 0
    fi

    rm -rf /deps/su3lib /deps/wigxjpf-"$WIGXJPF_VERSION" /deps/headers.tar.gz /deps/.stamp /deps/VERSIONS
    # Work in the container (a mounted directory may not support what git and tar need), then copy.
    tmp=/tmp/fetch
    rm -rf "$tmp"
    mkdir -p "$tmp"

    echo "== SU3lib $SU3LIB_COMMIT"
    git clone --quiet "$SU3LIB_URL" "$tmp/su3lib"
    git -C "$tmp/su3lib" checkout --quiet --detach "$SU3LIB_COMMIT"
    [ "$(git -C "$tmp/su3lib" rev-parse HEAD)" = "$SU3LIB_COMMIT" ]
    mkdir -p "$tmp/su3lib-files"
    git -C "$tmp/su3lib" archive "$SU3LIB_COMMIT" | tar -x -C "$tmp/su3lib-files"
    cp -r "$tmp/su3lib-files" /deps/su3lib

    echo "== WIGXJPF $WIGXJPF_VERSION"
    curl -fsSL -o "$tmp/wigxjpf.tar.gz" "$WIGXJPF_URL"
    echo "$WIGXJPF_SHA256  $tmp/wigxjpf.tar.gz" | sha256sum -c -
    tar -xzf "$tmp/wigxjpf.tar.gz" -C "$tmp"
    w=$tmp/wigxjpf-$WIGXJPF_VERSION
    # The static library only (without the quadruple-precision part, which SU3lib does not use).
    make -C "$w" CC=gcc-15 HAVE_QUADMATH=0 lib/libwigxjpf.a > "$tmp/wigxjpf-build.log" 2>&1 \
        || { cat "$tmp/wigxjpf-build.log"; exit 1; }
    rm -rf "$w/obj" "$w/bin" "$w"/gen/*.exe "$w"/gen/*.out "$w"/gen/*.err
    cp -r "$w" /deps/

    echo "== Boost headers"
    # One archive instead of 16,000 files: a build container unpacks it into its own file system, which is
    # much faster than compiling against headers in a mounted directory. GCC's quadmath.h goes with it:
    # SU3lib includes boost/multiprecision/float128.hpp, which needs this header also where float128 is not
    # used, and Clang and icx do not find it by themselves.
    mkdir -p "$tmp/headers/include" "$tmp/headers/compat"
    cp -r /usr/include/boost "$tmp/headers/include/boost"
    cp "$(gcc-15 -print-file-name=include/quadmath.h)" "$tmp/headers/compat/quadmath.h"
    tar -C "$tmp/headers" -czf "$tmp/headers.tar.gz" include compat
    cp "$tmp/headers.tar.gz" /deps/headers.tar.gz

    {
        echo "su3lib   $SU3LIB_URL $SU3LIB_COMMIT"
        echo "wigxjpf  $WIGXJPF_URL sha256 $WIGXJPF_SHA256"
        echo "         lib/libwigxjpf.a sha256 $(sha256sum "$w/lib/libwigxjpf.a" | cut -d' ' -f1)"
        echo "         built with: $(gcc-15 --version | head -n 1), CFLAGS of its Makefile (-O3 -fPIC -g)"
        echo "boost    libboost1.90-dev $(dpkg-query -W -f '${Version}' libboost1.90-dev) (Ubuntu $(. /etc/os-release && echo "$VERSION_ID"))"
        echo "         headers.tar.gz sha256 $(sha256sum /deps/headers.tar.gz | cut -d' ' -f1) (with quadmath.h of $(gcc-15 --version | head -n 1))"
    } > /deps/VERSIONS
    rm -rf "$tmp"
    echo "$stamp" > /deps/.stamp
    cat /deps/VERSIONS
}

# Clones a repository at a tag, checks that the tag is the pinned commit, and writes the files of the commit
# (without .git) to a new directory. Usage: checkout URL TAG COMMIT DEST
checkout() {
    rm -rf "$tmp/clone"
    git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$2" "$1" "$tmp/clone"
    [ "$(git -C "$tmp/clone" rev-parse 'HEAD^{commit}')" = "$3" ] \
        || { echo "error: $1 $2 is not the pinned commit $3" >&2; exit 1; }
    mkdir -p "$4"
    git -C "$tmp/clone" archive "$3" | tar -x -C "$4"
    rm -rf "$tmp/clone"
}

fetch_r2() {
    if [ -f /deps/.stamp-r2 ] && [ "$(cat /deps/.stamp-r2)" = "$stamp_r2" ]; then
        echo "== third-party code of R2 is up to date"
        return 0
    fi

    rm -rf /deps/u3lib /deps/libwignernj-"$WIGNERNJ_VERSION" /deps/eigen-"$EIGEN_VERSION" /deps/.stamp-r2 \
        /deps/VERSIONS-R2
    tmp=/tmp/fetch-r2
    rm -rf "$tmp"
    mkdir -p "$tmp"

    echo "== u3lib $U3LIB_COMMIT"
    git clone --quiet "$U3LIB_URL" "$tmp/u3lib-git"
    git -C "$tmp/u3lib-git" checkout --quiet --detach "$U3LIB_COMMIT"
    [ "$(git -C "$tmp/u3lib-git" rev-parse HEAD)" = "$U3LIB_COMMIT" ]
    mkdir -p "$tmp/u3lib"
    git -C "$tmp/u3lib-git" archive "$U3LIB_COMMIT" | tar -x -C "$tmp/u3lib"
    cp -r "$tmp/u3lib" /deps/u3lib

    echo "== libwignernj $WIGNERNJ_VERSION"
    w=$tmp/libwignernj-$WIGNERNJ_VERSION
    checkout "$WIGNERNJ_URL" "v$WIGNERNJ_VERSION" "$WIGNERNJ_COMMIT" "$w"
    # The C library as u3lib's configuration builds it (CMake, Release, shared library), without CMake: the
    # sources of the library in its CMakeLists.txt (with the default bigint backend), C99, -O3 -DNDEBUG, and
    # -fPIC -g. Without the link-time optimization that its CMakeLists.txt enables where it can.
    mkdir -p "$tmp/wj-obj" "$w/lib"
    for s in xalloc primes bigint pfrac scratch wigner_exact wigner3j wigner6j wigner9j clebsch racah fano_x \
             gaunt real_ylm_in_complex_ylm; do
        gcc-15 -std=c99 -O3 -DNDEBUG -fPIC -g -I"$w/include" -I"$w/src" -c "$w/src/$s.c" \
            -o "$tmp/wj-obj/$s.o" >> "$tmp/wignernj-build.log" 2>&1 \
            || { cat "$tmp/wignernj-build.log"; exit 1; }
    done
    gcc-15 -shared -Wl,-soname,libwignernj.so -o "$w/lib/libwignernj.so" "$tmp"/wj-obj/*.o -lm
    cp -r "$w" /deps/

    echo "== Eigen $EIGEN_VERSION"
    e=$tmp/eigen-$EIGEN_VERSION
    checkout "$EIGEN_URL" "$EIGEN_VERSION" "$EIGEN_COMMIT" "$tmp/eigen-all"
    mkdir -p "$e"
    cp -r "$tmp/eigen-all/Eigen" "$tmp"/eigen-all/COPYING.* "$tmp/eigen-all/README.md" "$e/"
    cp -r "$e" /deps/

    {
        echo "u3lib        $U3LIB_URL $U3LIB_COMMIT"
        echo "libwignernj  $WIGNERNJ_URL $WIGNERNJ_COMMIT (v$WIGNERNJ_VERSION)"
        echo "             lib/libwignernj.so sha256 $(sha256sum "$w/lib/libwignernj.so" | cut -d' ' -f1)"
        echo "             built with: $(gcc-15 --version | head -n 1), -std=c99 -O3 -DNDEBUG -fPIC -g"
        echo "eigen        $EIGEN_URL $EIGEN_COMMIT ($EIGEN_VERSION): Eigen/, COPYING.*, README.md"
        echo "             sha256 of the sorted list of the sha256 of its files:" \
            "$(cd "$e" && find . -type f | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -d' ' -f1)"
    } > /deps/VERSIONS-R2
    rm -rf "$tmp"
    echo "$stamp_r2" > /deps/.stamp-r2
    cat /deps/VERSIONS-R2
}

fetch_r1
fetch_r2
