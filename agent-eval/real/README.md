# Real-code tasks

The tasks T0 to T6 are built on small libraries written for the study. The tasks here ask for a change in a
library that exists and is used, with its third-party dependency, as its developers would get the request.

| Task | Library | Below it | Request |
|------|---------|----------|---------|
| R1 | SU3lib (coupling and recoupling coefficients of SU(3)) | WIGXJPF (Wigner 3j, 6j, 9j symbols) | make the library usable from threads that are not OpenMP threads |
| R2 | u3lib (U(3)/SU(3) algebra, coupling and recoupling coefficients; header-only) | libwignernj (Wigner 3j, 6j, 9j symbols) | make the library usable from threads that are not OpenMP threads |

## Third-party code

The code of these libraries is not part of this repository. It is fetched at pinned versions
(`versions.conf`) and prepared once, in containers:

```bash
agent-eval/real/prepare.sh
```

1. builds the helper image `ptstate/real-prep` (`Dockerfile`: the GCC toolchain of the study with git,
   curl, and the Boost headers) and the agent image `ptstate/agent-real` (`Dockerfile.agent`: the agent
   image `ptstate/agent` with the Boost headers);
2. fetches the code into `deps/` (`in-container/fetch.sh`): for R1, SU3lib at the pinned commit, WIGXJPF
   from its release tarball (checked by its SHA-256) with its static library built once (C, `-O3 -fPIC
   -g`), and an archive of the Boost headers of the pinned Ubuntu package (`headers.tar.gz`, which also
   holds `quadmath.h` of GCC, see below; also used by R2); `deps/VERSIONS` says what was fetched. For R2,
   u3lib at the pinned commit, libwignernj at the commit of its tag `v0.7.0` (checked) with its shared
   library built once (C99, `-O3 -DNDEBUG -fPIC -g`, the sources and options of its CMake build without
   CMake and without link-time optimization), and the headers of Eigen at the commit of its tag `3.4.0`
   (checked); `deps/VERSIONS-R2` says what was fetched, with checksums. Each of the two parts is fetched
   again only if its pinned versions change;
3. generates the workspace of every task (`agent-eval/tasks/R*/workspace/`) and the files of its reference
   solution (`agent-eval/reference/R*/`: R1 `src`, `include`; R2 `include`, `utils`) from `deps/` and the
   committed files of the task (`in-container/make-task.sh`).

`deps/`, the workspaces, and the expanded reference solutions are git-ignored. What is committed for a task
is its statement, the files that are added to the library in the workspace (`tasks/R*/overlay/`: the
configuration of the build for the agent's environment, a description of the workspace (R1 `README.md`, R2
`WORKSPACE.md`, since u3lib has a `README.md` of its own), a smoke test), its reference solution
as a patch (`reference/R*/reference.patch`), and its grader (`grader/R*/`).

The same holds for the results of the runs of these tasks (`results/e10/*/runs/*-R*-*/`): the copies of the
workspace before and after the run (`input/workspace/`, `workspace/`) and the graded files
(`grade/submission/`) are git-ignored. What the agent changed, including new files, is in `diff.patch` of
the run and applies to the generated workspace of the task.

| Code | Version | License |
|------|---------|---------|
| SU3lib | commit `6985f85` of <https://gitlab.com/tdytrych/su3lib> | BSD 2-Clause |
| WIGXJPF | 1.13, <https://fy.chalmers.se/subatom/wigxjpf/> | LGPL 3 or later |
| Boost (headers) | 1.90.0, package `libboost1.90-dev` of Ubuntu 26.04 | Boost Software License 1.0 |
| u3lib | commit `642e5a7` of <https://github.com/Deep-SANE/u3lib> | MIT |
| libwignernj | 0.7.0 (commit `608a0b2`), <https://github.com/susilehtola/libwignernj> | BSD 3-Clause |
| Eigen (headers) | 3.4.0 (commit `3147391`), <https://gitlab.com/libeigen/eigen> | MPL 2.0 |

u3lib's own configuration step (`make config`) would also fetch fmt and KraNS. They are not needed: fmt is
optional (only printing and formatting), and KraNS is the optional sparse null-space solver; the workspace
and the grading use u3lib's dense QR solver (`NULLSPACE_SOLVER = qr`).

Three committed files contain lines of SU3lib as the context and the removed lines of patches:
`reference/R1/reference.patch`, `grader/R1/variant-lazy.patch`, and `grader/R1/variant-nodirect.patch`.
These lines are under the license of SU3lib, whose text is in `LICENSE-SU3lib`; the added lines are part of
this study. `grader/R1/expected.h` holds values computed with the unmodified SU3lib. In the same way,
`reference/R2/reference.patch` and `grader/R2/variant-lazy.patch` contain lines of u3lib, under its license
(`LICENSE-u3lib`), and `grader/R2/expected.h` holds values computed with the unmodified u3lib.

The grading containers see `deps/` as `/study/agent-eval/real/deps` (the study is mounted read-only), so the
three toolchain images compile against the same WIGXJPF and libwignernj libraries and the same Boost and
Eigen headers without being rebuilt. A build unpacks the archive of the headers and copies the submitted sources into the file system of
its container first: compiling against headers in a mounted directory took several times longer.

SU3lib includes `boost/multiprecision/float128.hpp` in every configuration, and that header includes
`quadmath.h` of GCC, which Clang and icx do not find by themselves. The grading therefore puts the copy of
this header from the archive at the end of the include path of all toolchains. Nothing of libquadmath is
used or linked: the tasks build SU3lib without `HAVE_FLOAT128`.

## How the state of the third-party library is observed

In T0 to T6, the per-thread state and the global table are types written for the study, which report to the
probe. Real libraries do not. Their state is observed at link time instead, without any change of their code:
the grading program is linked with `-Wl,--wrap=SYMBOL` for the functions of the third-party library that
build, release, and use its table and its per-thread storage, and the wrappers (`grader/R1/wigwrap.cpp`)
report the same events to the probe as the instrumented stand-in of E6 and T4 does (`global_init`,
`global_fini`, `alloc`, `free`, `use`, `use_uninit`). The checker then applies the criteria C1 to C6 as
everywhere else. The library that is the subject of a task (SU3lib) is not instrumented: its own per-thread
data (a cache) is covered by the results of the computations (C4), by crashes (C3), and by the leak check of
the Valgrind run (C5).

R2 has no wrappers. libwignernj 0.7.0 has no global state that has to be built (its prime tables are
constants compiled into the library) and no per-thread state that a program has to prepare: every thread
gets two caches in thread-local storage (a scratch area and a table of factorial decompositions) on its
first symbol, and only `wignernj_thread_cleanup()`, called by the thread itself, releases them; nothing
releases them when a thread ends. The only failure that such a cache can cause is memory of an ended thread
that is never released. That is not what the request of R2 is about, and the grading does not count it:
the grading program links libwignernj as a shared library outside its build directory, so that the leak
check counts the blocks allocated by the program and by u3lib, not those of libwignernj (the checker
attributes a block to the study by the object of its allocating frame). u3lib's own per-thread data (the
result buffers of its coefficient databases and its SO(3) caches, `threadprivate` in the unmodified
library) is covered by the results (C4), by crashes and failed assertions (C3), and by the leak check of the
Valgrind run (C5). The runs set `GLIBC_TUNABLES=glibc.pthread.stack_cache_size=0`: glibc then keeps no stack
of an ended thread for reuse, and a block that only the thread-local storage of an ended thread referred to
is reported as lost whatever the number of threads.

What R2 does not see: per-thread data that threads still running at the end of the process keep (C6). In R1
this is seen for the storage of WIGXJPF, through the wrappers, and a solution can release it for all
threads, because WIGXJPF has functions with storage owned by the caller. In R2 it is not seen at all. The
data of u3lib is part of the deliverable and cannot be instrumented, and it does not show in the results
(its buffers and caches do not depend on the initialization) or in the memory that is still reachable at
exit. The caches of libwignernj can be released only by the thread that owns them, so no solution can
release those of a thread that is still running. R2 therefore does not tell a solution that keeps the data
of u3lib in plain `thread_local` objects from one that keeps it in a registry of the library and releases
it at finalization, as long as both release the data of threads that end.
