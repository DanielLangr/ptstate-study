// Task T3: maps the C interface that the program scenarios of E5 (programs/e5/main.cpp) expect from a
// library to the computing layer of the task; the scenarios of E5 are the hidden front ends. As in T1, the
// layer requires no per-thread call, and the program calls shutdown() where E5 finalizes a library.
#include "engine.hpp"

extern "C" {
// TRAIT_FINALIZE of programs/e5/api.hpp.
unsigned lib_traits() { return 16u; }
void lib_global_init() {}
void lib_global_fini() {}
void lib_thread_init() {}
void lib_thread_fini() {}
void lib_reset() {}
void lib_finalize() { engine::shutdown(); }
long lib_compute(long x) { return engine::evaluate(x); }
}
