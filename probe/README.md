# Probe

`probe.h` and `probe.c` form `libprobe.so`, through which library variants and program scenarios report per-thread
events. The library is built into `ptstate/runtime` and preloaded into every run; besides recording events, it
interposes `pthread_create` and `pthread_exit` to observe the OS threads. It disables itself in the wrapper
programs of the run scripts (`env`, `timeout`, the valgrind launcher), which inherit `LD_PRELOAD`. The checker (`tools/check.py`) judges each
run only from this record, the exit status, and valgrind, so the criteria are defined in one place.

Output: JSON Lines in the file named by `PROBE_FILE`, one event per line:

```json
{"seq":12,"t":1830211,"tid":61,"api":"omp:r1:t2","ev":"ctor","obj":"cache","addr":"0x7f...","val":0}
```

`seq` orders the events of all threads, `t` is in nanoseconds since the probe was loaded, `tid` is the OS thread
ID, and `api` is the label of the API-level thread last begun in that OS thread.

## Events recorded by the probe itself

| Event           | Meaning                                                                                  |
|-----------------|------------------------------------------------------------------------------------------|
| `process_start` | The probe was loaded; `val` is the process ID (the ID of the main thread).               |
| `os_start`      | A new OS thread started; `val` has the creating thread (`parent`) and the shared object that called `pthread_create` (`creator`, e.g. `libgomp.so.1`). |
| `os_return`     | The start routine of the OS thread returned (thread-exit destructors follow).            |
| `os_exit_call`  | The thread called `pthread_exit`.                                                        |
| `alive_at_exit` | In the ELF destructor of the probe, which runs at process exit after the `atexit` handlers, static destructors, and ELF destructors of the other libraries: the thread `val` still exists. |
| `process_end`   | Last event of a process that exited normally.                                            |

## Events recorded by libraries and programs

| Event                          | Meaning                                                                    |
|--------------------------------|----------------------------------------------------------------------------|
| `api_begin`, `api_end`         | Begin and end of an API-level thread (`probe_api_begin(label)`).            |
| `main_end`                     | The program is about to return from `main`.                                 |
| `ctor`, `dtor`                 | Constructor and destructor of per-thread data (`obj`, `addr`).              |
| `init`, `fini`                 | Explicit per-thread initialization and finalization functions.              |
| `alloc`, `free`                | A per-thread object was created or released (state-level leak accounting). An object whose name ends with `+ext` has a finalization with an external effect, which records `flush` with the same address. |
| `global_init`, `global_fini`   | Global (process-level) initialization and finalization of a library.        |
| `finalize`                     | A process-level finalization function of a library ran.                     |
| `use`                          | Per-thread data were used in an initialized state.                          |
| `use_uninit`                   | Per-thread data were used without being initialized (detected through the field `magic != PROBE_MAGIC`). |
| `stale`                        | State that should be fresh for an API-level thread still held a value from a previous one. |
| `check_fail`                   | A result was wrong.                                                         |
| `region_begin`, `region_end`   | Begin and end of a parallel region or phase (informative).                  |
| `x_...`                        | Experiment-specific values; the checker records their count and the sum of their values per event and object name. |
