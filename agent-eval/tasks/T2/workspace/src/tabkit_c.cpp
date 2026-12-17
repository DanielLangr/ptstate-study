// tabkit as a shared library: the C interface over the header-only library.
// DO NOT CHANGE THIS FILE. The library is tested with the original copy of it.
#include "tabkit/tabkit.hpp"

extern "C" {
void tabkit_global_init() { tabkit::global_init(); }
void tabkit_global_fini() { tabkit::global_fini(); }
void tabkit_thread_init() { tabkit::thread_init(); }
void tabkit_thread_fini() { tabkit::thread_fini(); }
long tabkit_compute(long x) { return tabkit::compute(x); }
}
