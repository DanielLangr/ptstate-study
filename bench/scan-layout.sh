#!/bin/sh
# Diagnostic for E9 (not part of the experiment): the times of one benchmark binary, in one thread, against
# the position of its state within a page.
#
# Usage: bench/scan-layout.sh heap|stack|tls BINARY [ARG...]
#
#   heap    shift the heap by 0, 64, ..., 4032 bytes before the state is created (BENCH_HEAP_PAD)
#   stack   shift the stack by 0, 64, ..., 4032 bytes before the measured function is called (BENCH_STACK_PAD)
#   tls     move the TLS block of the main thread by changing the size of the static TLS area in steps
#           of 64 bytes (GLIBC_TUNABLES=glibc.rtld.optional_static_tls); the random shifts of the heap
#           and of the stack are those of BENCH_SEED=1
#
# Prints one line per position: the shift, nanoseconds per access, nanoseconds per kernel call. Run it in
# the image ptstate/runtime with the build directory of E9 (BUILD_ONLY=1 tools/run-experiment.sh e9) mounted,
# on a machine in its benchmark mode, for example:
#
#   podman run --rm -v "$PWD:/study:ro" -v "$PWD/build:/build" ptstate/runtime \
#       sh /study/bench/scan-layout.sh heap /build/e9/bin/exe-tl_ptr-clang-22
#
# ARG... follow the thread count 1 on the command line of the binary (the library, for a dlopen binary).

set -eu
[ $# -ge 2 ] || { echo "usage: $0 heap|stack|tls BINARY [ARG...]" >&2; exit 2; }
what=$1
bin=$2
shift 2
export LD_LIBRARY_PATH="${INTEL_LD_LIBRARY_PATH:+$INTEL_LD_LIBRARY_PATH:}${LD_LIBRARY_PATH:-}"
export OMP_PLACES=cores OMP_PROC_BIND=close BENCH_REPETITIONS=1
last=4032
[ "$what" = tls ] && last=1984
p=0
while [ "$p" -le "$last" ]; do
    case "$what" in
    heap) out=$(BENCH_HEAP_PAD=$p BENCH_STACK_PAD=0 "$bin" 1 "$@") ;;
    stack) out=$(BENCH_HEAP_PAD=0 BENCH_STACK_PAD=$p "$bin" 1 "$@") ;;
    tls) out=$(GLIBC_TUNABLES=glibc.rtld.optional_static_tls=$((512 + p)) BENCH_SEED=1 "$bin" 1 "$@") ;;
    *) echo "usage: $0 heap|stack|tls BINARY [ARG...]" >&2; exit 2 ;;
    esac
    echo "$out" | awk -F, -v p="$p" '$1 == "access" {a = $4} $1 == "kernel" {k = $4} END {print p, a, k}'
    p=$((p + 64))
done
