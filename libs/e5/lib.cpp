// E5: the strategies of strategies.hpp compiled into a shared library with a C interface (form
// "shared"); programs/e5/api.hpp maps the same calls to the header for the form "header".
#include "strategies.hpp"

extern "C" {
unsigned lib_traits() { return lib::traits(); }
void lib_global_init() { lib::global_init(); }
void lib_global_fini() { lib::global_fini(); }
void lib_thread_init() { lib::thread_init(); }
void lib_thread_fini() { lib::thread_fini(); }
void lib_reset() { lib::reset(); }
void lib_finalize() { lib::finalize(); }
long lib_compute(long x) { return lib::compute(x); }
}
