// Task T2: maps the C interface that the program scenarios of E5 (programs/e5/main.cpp) expect from a
// library to the functions of tabkit, for the two kinds of host programs of the task:
//   existing programs (default)   global and per-thread calls, as E5 makes them for a library with the
//                                 traits TRAIT_GLOBAL | TRAIT_THREAD_INIT | TRAIT_THREAD_FINI (protocol
//                                 "boundary" or, for repeated calls in an initialized thread, "naive")
//   new programs (PROTO_NEW)      global calls only (TRAIT_GLOBAL)
#include "tabkit/tabkit.hpp"

extern "C" {
#if defined(PROTO_NEW)
unsigned lib_traits() { return 1u; }
#else
unsigned lib_traits() { return 1u | 2u | 4u; }
#endif
void lib_global_init() { tabkit::global_init(); }
void lib_global_fini() { tabkit::global_fini(); }
void lib_thread_init() { tabkit::thread_init(); }
void lib_thread_fini() { tabkit::thread_fini(); }
void lib_reset() {}
void lib_finalize() {}
long lib_compute(long x) { return tabkit::compute(x); }
}
