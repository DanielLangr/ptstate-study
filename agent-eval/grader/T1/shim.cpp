// Task T1: maps the C interface that the program scenarios of E5 (programs/e5/main.cpp, forms "shared"
// and "dlopen") expect from a library to the interface of the task. The library requires no per-thread call
// and has one process-level function, shutdown(): the program of E5 then makes no call besides compute()
// and calls shutdown() where E5 finalizes a library (at the end of main; not in the scenarios
// "exit_busy_nofin" and "late_use_nofin"). This is how E5 itself runs the strategies with a process-level
// finalization only.
//
// Compiled together with main.cpp, this file gives the form "header" (the library is part of the program);
// compiled alone into a shared library, the forms "shared" and "dlopen".
#include "numkit/numkit.hpp"

extern "C" {
// TRAIT_FINALIZE of programs/e5/api.hpp.
unsigned lib_traits() { return 16u; }
void lib_global_init() {}
void lib_global_fini() {}
void lib_thread_init() {}
void lib_thread_fini() {}
void lib_reset() {}
void lib_finalize() { numkit::shutdown(); }
long lib_compute(long x) { return numkit::compute(x); }
}
