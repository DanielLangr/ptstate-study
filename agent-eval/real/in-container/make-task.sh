#!/bin/sh
# Generates the workspace of a real-code task (/workspace) and the files of its reference solution
# (/reference); runs in the image ptstate/real-prep (called by prepare.sh).
#
# Usage: make-task.sh TASK
#
# R1: the workspace is SU3lib at the pinned commit, with the files of tasks/R1/overlay copied over it
# (configuration for this environment, README.md, smoke test), the list of headers in its makefiles
# corrected, and WIGXJPF, with its prebuilt library, in third_party/. The reference solution is
# reference/R1/reference.patch applied to src/ and include/ of SU3lib; the patched directories are written
# next to the patch.
#
# R2: the workspace is u3lib at the pinned commit, with the files of tasks/R2/overlay copied over it
# (configuration for this environment, WORKSPACE.md, smoke test), and libwignernj, with its prebuilt
# library, and the Eigen headers in third_party/. The reference solution is reference/R2/reference.patch
# applied to include/ and utils/ of u3lib (header-only); the patched directories are written next to the
# patch.

set -eu

task=$1
deps=/study/agent-eval/real/deps
tdir=/study/agent-eval/tasks/$task
stampfile=.stamp
[ "$task" = R2 ] && stampfile=.stamp-r2
[ -f "$deps/$stampfile" ] || { echo "error: no third-party code in agent-eval/real/deps (prepare.sh)" >&2; exit 1; }

# Applies a patch (-p1) to a copy of directories of a library in a new directory.
# Usage: patched DIR PATCH LIBRARY_DIR SUBDIR...
patched() {
    pdir=$1 patch=$2 lib=$3
    shift 3
    rm -rf "$pdir"
    mkdir -p "$pdir"
    for d in "$@"; do cp -r "$lib/$d" "$pdir/"; done
    (cd "$pdir" && git apply --whitespace=nowarn -p1 "$patch")
}

case "$task" in
R1)
    tmp=/tmp/make-task
    rm -rf "$tmp"
    mkdir -p "$tmp/ws/third_party"
    cp -r "$deps/su3lib/." "$tmp/ws/"
    cp -r "$tdir/overlay/." "$tmp/ws/"
    # The makefiles of SU3lib name a directory of headers that does not exist (include/su3), so a changed
    # header would not rebuild anything.
    sed -i 's|^DEPS = .*|DEPS = $(wildcard ../include/*.h ../include/impl/*.h)|' "$tmp/ws/src/Makefile" \
        "$tmp/ws/tools/Makefile"
    # The prebuilt library of WIGXJPF belongs to the workspace although SU3lib ignores libraries.
    printf '%s\n' '' 'tests/smoke' '!third_party/wigxjpf-1.13/lib/libwigxjpf.a' >> "$tmp/ws/.gitignore"
    cp -r "$deps/wigxjpf-1.13" "$tmp/ws/third_party/"
    find /workspace -mindepth 1 -delete
    cp -r "$tmp/ws/." /workspace/

    patched "$tmp/ref" /study/agent-eval/reference/R1/reference.patch "$deps/su3lib" src include
    rm -rf /reference/src /reference/include
    cp -r "$tmp/ref/src" "$tmp/ref/include" /reference/
    ;;
R2)
    tmp=/tmp/make-task
    rm -rf "$tmp"
    mkdir -p "$tmp/ws/third_party"
    cp -r "$deps/u3lib/." "$tmp/ws/"
    cp -r "$tdir/overlay/." "$tmp/ws/"
    # u3lib ignores the file that its configuration step writes; here it belongs to the workspace.
    printf '%s\n' '' '!config/config.generated.mk' >> "$tmp/ws/.gitignore"
    cp -r "$deps/libwignernj-0.7.0" "$deps/eigen-3.4.0" "$tmp/ws/third_party/"
    find /workspace -mindepth 1 -delete
    cp -r "$tmp/ws/." /workspace/

    patched "$tmp/ref" /study/agent-eval/reference/R2/reference.patch "$deps/u3lib" include utils
    rm -rf /reference/include /reference/utils
    cp -r "$tmp/ref/include" "$tmp/ref/utils" /reference/
    ;;
*)
    echo "error: unknown task $task" >&2
    exit 1
    ;;
esac
echo "$task: workspace with $(find /workspace -type f | wc -l) files"
