# Helper images

Images that the experiments use besides the toolchains (`toolchains/`). Both derive from `ptstate/base`.

| Image             | Dockerfile                 | Content                                                                 |
|-------------------|----------------------------|-------------------------------------------------------------------------|
| `ptstate/runtime` | `runtime/Dockerfile`       | Run-time libraries of all toolchains, valgrind, and the probe.          |
| `ptstate/py`      | `py/Dockerfile`            | Python with PyYAML, pandas, and matplotlib for the tools and analysis.  |

## Runtime image

All configurations run in `ptstate/runtime`, so that a program and a library built with different toolchains run
in one process:

- GNU: `libgomp.so.1` and `libstdc++.so.6` (the GCC 16 snapshot, as in `gcc-15`);
- LLVM: `libomp.so.5` 22.1.2;
- oneTBB of the distribution (`libtbb.so.12`, 2022.3.0) in the default library path;
- Intel: `libiomp5.so`, the Intel math and support libraries, and Intel oneTBB, copied from `ptstate/icx-2026.2`
  to the same paths. They are not in the default library path: configurations that involve the Intel toolchain run
  with `LD_LIBRARY_PATH` set as the `setvars.sh` script of Intel would set it (`INTEL_LD_LIBRARY_PATH`), so in
  those runs Intel oneTBB takes precedence over that of the distribution;
- the probe (`/opt/study/probe/libprobe.so`, built from `probe/` with GCC 15), preloaded into every run;
- valgrind 3.26.0.

Build (from the root of the repository; the toolchain images must exist):

```bash
tools/build-images.sh
```
